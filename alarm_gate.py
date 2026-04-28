import tkinter as tk
from tkinter import messagebox
from datetime import datetime
from typing import Callable, Optional
from database import DatabaseManager
from config import ALARM_CONFIG


class AlarmSystem:
    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager
        self.enable_alarm = ALARM_CONFIG.get('enable_alarm', True)
        self.enable_sound = ALARM_CONFIG.get('alarm_sound', True)
        self.enable_popup = ALARM_CONFIG.get('alarm_popup', True)
        
        self.alarm_callbacks = []
        self.last_alarm_time = {}
    
    def register_alarm_callback(self, callback: Callable):
        self.alarm_callbacks.append(callback)
    
    def check_plate(self, plate_number: str, confidence: float = 0.0) -> dict:
        if not self.enable_alarm:
            return {'alarm': False, 'type': None, 'message': '预警系统未启用'}
        
        is_blacklisted, blacklist_info = self.db.is_blacklisted(plate_number)
        
        if is_blacklisted:
            alarm_type = 'blacklist'
            message = f"黑名单车牌预警: {plate_number}"
            if blacklist_info and blacklist_info.get('reason'):
                message += f" - 原因: {blacklist_info['reason']}"
            
            self._trigger_alarm(plate_number, alarm_type, message, blacklist_info)
            return {
                'alarm': True,
                'type': alarm_type,
                'message': message,
                'info': blacklist_info
            }
        
        now = datetime.now()
        if plate_number in self.last_alarm_time:
            time_diff = (now - self.last_alarm_time[plate_number]).total_seconds()
            if time_diff < 60:
                return {
                    'alarm': True,
                    'type': 'suspicious',
                    'message': f"疑似套牌: {plate_number} - 短时间内多次出现",
                    'info': {'last_seen': self.last_alarm_time[plate_number]}
                }
        
        self.last_alarm_time[plate_number] = now
        
        return {'alarm': False, 'type': None, 'message': '正常'}
    
    def check_suspicious_activity(self, plate_number: str, 
                                    location: str = None,
                                    time_window: int = 300) -> dict:
        if not self.enable_alarm:
            return {'alarm': False}
        
        recent_records = self.db.get_recognition_records(
            plate_number=plate_number,
            limit=10
        )
        
        now = datetime.now()
        recent_count = 0
        
        for record in recent_records:
            try:
                record_time = datetime.fromisoformat(record['recognition_time'])
                time_diff = (now - record_time).total_seconds()
                if time_diff < time_window:
                    recent_count += 1
            except:
                continue
        
        if recent_count >= 3:
            alarm_type = 'suspicious'
            message = f"可疑活动: {plate_number} - {time_window}秒内出现{recent_count}次"
            
            self._trigger_alarm(plate_number, alarm_type, message)
            return {
                'alarm': True,
                'type': alarm_type,
                'message': message,
                'count': recent_count
            }
        
        return {'alarm': False}
    
    def _trigger_alarm(self, plate_number: str, alarm_type: str, 
                        message: str, info: dict = None):
        self.db.add_alarm_record(
            plate_number=plate_number,
            alarm_type=alarm_type,
            description=message
        )
        
        if self.enable_popup:
            self._show_alarm_popup(plate_number, alarm_type, message)
        
        for callback in self.alarm_callbacks:
            try:
                callback({
                    'plate_number': plate_number,
                    'alarm_type': alarm_type,
                    'message': message,
                    'info': info,
                    'time': datetime.now().isoformat()
                })
            except Exception as e:
                print(f"执行告警回调失败: {e}")
    
    def _show_alarm_popup(self, plate_number: str, alarm_type: str, message: str):
        try:
            alarm_window = tk.Toplevel()
            alarm_window.title("⚠️ 预警告警")
            alarm_window.geometry("400x200")
            alarm_window.configure(bg='#ffcccc')
            
            alarm_window.attributes('-topmost', True)
            
            type_label = tk.Label(alarm_window, text=f"告警类型: {alarm_type}", 
                                  font=("Arial", 12, "bold"), bg='#ffcccc')
            type_label.pack(pady=10)
            
            plate_label = tk.Label(alarm_window, text=f"车牌号码: {plate_number}", 
                                   font=("Arial", 14, "bold"), bg='#ffcccc', fg='red')
            plate_label.pack(pady=10)
            
            msg_label = tk.Label(alarm_window, text=message, 
                                 font=("Arial", 10), bg='#ffcccc', wraplength=350)
            msg_label.pack(pady=10)
            
            close_btn = tk.Button(alarm_window, text="确认", 
                                  command=alarm_window.destroy,
                                  font=("Arial", 12), bg='#ff6666')
            close_btn.pack(pady=10)
            
        except Exception as e:
            print(f"显示告警弹窗失败: {e}")
    
    def get_pending_alarms(self, limit: int = 50) -> list:
        return self.db.get_alarm_records(handled=False, limit=limit)
    
    def handle_alarm(self, alarm_id: int, handled_by: str, notes: str = None) -> bool:
        return self.db.handle_alarm(alarm_id, handled_by, notes)
    
    def add_to_blacklist(self, plate_number: str, reason: str = None,
                          added_by: str = None) -> int:
        return self.db.add_to_blacklist(plate_number, reason, added_by)
    
    def remove_from_blacklist(self, plate_number: str) -> bool:
        return self.db.remove_from_blacklist(plate_number)
    
    def get_blacklist(self) -> list:
        return self.db.get_blacklist(is_active=True)


class GateController:
    def __init__(self, db_manager: DatabaseManager, enable_gate: bool = False):
        self.db = db_manager
        self.enable_gate = enable_gate
        self.is_open = False
        self.gate_status = "closed"
    
    def open_gate(self, plate_number: str = None, operator: str = None,
                  notes: str = None) -> dict:
        result = {
            'success': False,
            'message': '',
            'action': 'open'
        }
        
        if not self.enable_gate:
            result['message'] = '道闸系统未启用（模拟模式）'
            result['success'] = True
            self._log_gate_action(plate_number, 'open', operator, '模拟成功', notes)
            self.gate_status = "open"
            self.is_open = True
            return result
        
        try:
            self._send_gate_command('open')
            self.gate_status = "open"
            self.is_open = True
            result['success'] = True
            result['message'] = '道闸已打开'
            self._log_gate_action(plate_number, 'open', operator, '成功', notes)
        except Exception as e:
            result['message'] = f'道闸打开失败: {str(e)}'
            self._log_gate_action(plate_number, 'open', operator, '失败', notes)
        
        return result
    
    def close_gate(self, plate_number: str = None, operator: str = None,
                   notes: str = None) -> dict:
        result = {
            'success': False,
            'message': '',
            'action': 'close'
        }
        
        if not self.enable_gate:
            result['message'] = '道闸系统未启用（模拟模式）'
            result['success'] = True
            self._log_gate_action(plate_number, 'close', operator, '模拟成功', notes)
            self.gate_status = "closed"
            self.is_open = False
            return result
        
        try:
            self._send_gate_command('close')
            self.gate_status = "closed"
            self.is_open = False
            result['success'] = True
            result['message'] = '道闸已关闭'
            self._log_gate_action(plate_number, 'close', operator, '成功', notes)
        except Exception as e:
            result['message'] = f'道闸关闭失败: {str(e)}'
            self._log_gate_action(plate_number, 'close', operator, '失败', notes)
        
        return result
    
    def _send_gate_command(self, command: str):
        pass
    
    def _log_gate_action(self, plate_number: str, action: str, 
                          operator: str, result: str, notes: str):
        self.db.add_gate_log(
            plate_number=plate_number,
            action=action,
            operator=operator,
            result=result,
            notes=notes
        )
    
    def get_status(self) -> dict:
        return {
            'enabled': self.enable_gate,
            'is_open': self.is_open,
            'status': self.gate_status
        }
    
    def process_vehicle(self, plate_number: str, confidence: float = 0.0,
                         operator: str = None) -> dict:
        result = {
            'action': 'none',
            'allowed': False,
            'message': '',
            'gate_result': None
        }
        
        is_blacklisted, blacklist_info = self.db.is_blacklisted(plate_number)
        if is_blacklisted:
            result['action'] = 'deny'
            result['allowed'] = False
            result['message'] = f"禁止通行: 黑名单车辆 {plate_number}"
            return result
        
        is_whitelisted, whitelist_info = self.db.is_whitelisted(plate_number)
        if is_whitelisted:
            result['action'] = 'allow'
            result['allowed'] = True
            result['message'] = f"允许通行: 白名单车辆 {plate_number}"
            result['gate_result'] = self.open_gate(
                plate_number=plate_number,
                operator=operator,
                notes=f"白名单放行: {whitelist_info.get('owner_name', '未知')}"
            )
            return result
        
        if confidence >= 0.8:
            result['action'] = 'allow'
            result['allowed'] = True
            result['message'] = f"允许通行: 识别置信度 {confidence:.2f}"
            result['gate_result'] = self.open_gate(
                plate_number=plate_number,
                operator=operator,
                notes=f"高置信度放行: {confidence:.2f}"
            )
        else:
            result['action'] = 'review'
            result['allowed'] = False
            result['message'] = f"需人工审核: 识别置信度 {confidence:.2f}"
        
        return result
