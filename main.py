import cv2
import numpy as np
import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext, filedialog
from PIL import Image, ImageTk
from datetime import datetime, timedelta
import threading
import os

from config import CAMERA_CONFIG, RECOGNITION_CONFIG
from preprocessing import ImagePreprocessor
from recognition import PlateRecognizer
from database import DatabaseManager
from alarm_gate import AlarmSystem, GateController


class LoginWindow:
    def __init__(self, root, db_manager: DatabaseManager, on_login_success):
        self.root = root
        self.db = db_manager
        self.on_login_success = on_login_success
        
        self.root.title("车牌识别系统 - 登录")
        self.root.geometry("400x300")
        self.root.resizable(False, False)
        
        self._setup_ui()
    
    def _setup_ui(self):
        main_frame = ttk.Frame(self.root, padding="30")
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        title_label = ttk.Label(main_frame, text="车牌识别系统", 
                                font=("Arial", 18, "bold"))
        title_label.pack(pady=10)
        
        subtitle_label = ttk.Label(main_frame, text="智能交通管控平台", 
                                   font=("Arial", 10))
        subtitle_label.pack(pady=(0, 20))
        
        login_frame = ttk.LabelFrame(main_frame, text="用户登录", padding="10")
        login_frame.pack(fill=tk.X, pady=10)
        
        ttk.Label(login_frame, text="用户名:").grid(row=0, column=0, sticky=tk.W, pady=5)
        self.username_entry = ttk.Entry(login_frame, width=25)
        self.username_entry.grid(row=0, column=1, sticky=tk.W, pady=5, padx=5)
        self.username_entry.insert(0, "admin")
        
        ttk.Label(login_frame, text="密码:").grid(row=1, column=0, sticky=tk.W, pady=5)
        self.password_entry = ttk.Entry(login_frame, width=25, show="*")
        self.password_entry.grid(row=1, column=1, sticky=tk.W, pady=5, padx=5)
        self.password_entry.insert(0, "admin123")
        
        button_frame = ttk.Frame(main_frame)
        button_frame.pack(pady=20)
        
        login_btn = ttk.Button(button_frame, text="登录", command=self._do_login, width=10)
        login_btn.pack(side=tk.LEFT, padx=10)
        
        cancel_btn = ttk.Button(button_frame, text="退出", command=self.root.quit, width=10)
        cancel_btn.pack(side=tk.LEFT, padx=10)
        
        hint_frame = ttk.Frame(main_frame)
        hint_frame.pack(fill=tk.X, pady=10)
        
        ttk.Label(hint_frame, text="默认账号: admin / admin123 (管理员)", 
                 font=("Arial", 8), foreground="gray").pack()
        ttk.Label(hint_frame, text="         operator / operator123 (操作员)", 
                 font=("Arial", 8), foreground="gray").pack()
        
        self.password_entry.bind('<Return>', lambda e: self._do_login())
    
    def _do_login(self):
        username = self.username_entry.get().strip()
        password = self.password_entry.get().strip()
        
        if not username or not password:
            messagebox.showwarning("警告", "请输入用户名和密码")
            return
        
        user = self.db.verify_user(username, password)
        
        if user:
            self.db.update_last_login(user['id'])
            messagebox.showinfo("登录成功", f"欢迎回来，{user['real_name']}！\n角色: {user['role']}")
            self.on_login_success(user)
        else:
            messagebox.showerror("登录失败", "用户名或密码错误")


class AdvancedPlateSystem:
    def __init__(self, root, user: dict):
        self.root = root
        self.current_user = user
        
        self.root.title("车牌识别系统 - 智能交通管控平台")
        self.root.geometry("1200x800")
        self.root.minsize(1000, 700)
        
        self.is_running = False
        self.auto_recognize = False
        self.cap = None
        self.current_frame = None
        
        self.db = DatabaseManager()
        self.preprocessor = ImagePreprocessor()
        self.recognizer = PlateRecognizer()
        self.alarm_system = AlarmSystem(self.db)
        self.gate_controller = GateController(self.db, enable_gate=False)
        
        self.alarm_system.register_alarm_callback(self._on_alarm_received)
        
        self._setup_ui()
        self._update_status_bar()
        
        if self.current_user['role'] != 'admin':
            self._hide_admin_controls()
    
    def _setup_ui(self):
        self.menu_bar = tk.Menu(self.root)
        self.root.config(menu=self.menu_bar)
        
        file_menu = tk.Menu(self.menu_bar, tearoff=0)
        self.menu_bar.add_cascade(label="文件", menu=file_menu)
        file_menu.add_command(label="打开图片文件", command=self._open_image_file)
        file_menu.add_separator()
        file_menu.add_command(label="退出", command=self.on_closing)
        
        data_menu = tk.Menu(self.menu_bar, tearoff=0)
        self.menu_bar.add_cascade(label="数据管理", menu=data_menu)
        data_menu.add_command(label="识别记录", command=self._show_records_window)
        data_menu.add_command(label="数据统计", command=self._show_statistics_window)
        data_menu.add_command(label="导出数据", command=self._export_data)
        
        manage_menu = tk.Menu(self.menu_bar, tearoff=0)
        self.menu_bar.add_cascade(label="名单管理", menu=manage_menu)
        manage_menu.add_command(label="黑名单管理", command=self._show_blacklist_window)
        manage_menu.add_command(label="白名单管理", command=self._show_whitelist_window)
        
        alarm_menu = tk.Menu(self.menu_bar, tearoff=0)
        self.menu_bar.add_cascade(label="预警管理", menu=alarm_menu)
        alarm_menu.add_command(label="待处理预警", command=self._show_pending_alarms)
        alarm_menu.add_command(label="预警记录", command=self._show_alarm_history)
        
        gate_menu = tk.Menu(self.menu_bar, tearoff=0)
        self.menu_bar.add_cascade(label="道闸控制", menu=gate_menu)
        gate_menu.add_command(label="手动开闸", command=lambda: self._manual_gate_control('open'))
        gate_menu.add_command(label="手动关闸", command=lambda: self._manual_gate_control('close'))
        gate_menu.add_separator()
        gate_menu.add_command(label="道闸状态", command=self._show_gate_status)
        
        help_menu = tk.Menu(self.menu_bar, tearoff=0)
        self.menu_bar.add_cascade(label="帮助", menu=help_menu)
        help_menu.add_command(label="关于", command=self._show_about)
        
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        left_frame = ttk.Frame(main_frame)
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 5))
        
        video_frame = ttk.LabelFrame(left_frame, text="实时采集画面", padding="5")
        video_frame.pack(fill=tk.BOTH, expand=True)
        
        self.video_label = ttk.Label(video_frame, text="摄像头未启动", 
                                      font=("Arial", 14), foreground="gray")
        self.video_label.pack(fill=tk.BOTH, expand=True)
        
        info_frame = ttk.Frame(left_frame)
        info_frame.pack(fill=tk.X, pady=5)
        
        self.brightness_label = ttk.Label(info_frame, text="光线: --")
        self.brightness_label.pack(side=tk.LEFT, padx=5)
        
        self.gate_status_label = ttk.Label(info_frame, text="道闸: 关闭", foreground="red")
        self.gate_status_label.pack(side=tk.LEFT, padx=5)
        
        self.user_label = ttk.Label(info_frame, text=f"用户: {self.current_user['real_name']} ({self.current_user['role']})")
        self.user_label.pack(side=tk.RIGHT, padx=5)
        
        right_frame = ttk.Frame(main_frame, width=350)
        right_frame.pack(side=tk.RIGHT, fill=tk.Y, padx=(5, 0))
        right_frame.pack_propagate(False)
        
        result_frame = ttk.LabelFrame(right_frame, text="识别结果", padding="10")
        result_frame.pack(fill=tk.X, pady=5)
        
        self.plate_label = ttk.Label(result_frame, text="--", 
                                       font=("Arial", 20, "bold"), foreground="blue")
        self.plate_label.pack(pady=5)
        
        self.confidence_label = ttk.Label(result_frame, text="置信度: --")
        self.confidence_label.pack(pady=2)
        
        self.status_detail_label = ttk.Label(result_frame, text="状态: 等待识别", foreground="gray")
        self.status_detail_label.pack(pady=2)
        
        control_frame = ttk.LabelFrame(right_frame, text="操作控制", padding="10")
        control_frame.pack(fill=tk.X, pady=5)
        
        self.start_btn = ttk.Button(control_frame, text="启动摄像头", command=self.start_capture)
        self.start_btn.pack(fill=tk.X, pady=3)
        
        self.stop_btn = ttk.Button(control_frame, text="停止摄像头", command=self.stop_capture, state=tk.DISABLED)
        self.stop_btn.pack(fill=tk.X, pady=3)
        
        self.auto_recognize_var = tk.BooleanVar(value=False)
        self.auto_recognize_check = ttk.Checkbutton(control_frame, text="自动识别模式", 
                                                       variable=self.auto_recognize_var,
                                                       command=self._toggle_auto_recognize)
        self.auto_recognize_check.pack(fill=tk.X, pady=3)
        
        self.recognize_btn = ttk.Button(control_frame, text="手动识别", command=self.manual_recognize)
        self.recognize_btn.pack(fill=tk.X, pady=3)
        
        self.open_gate_btn = ttk.Button(control_frame, text="手动开闸", 
                                         command=lambda: self._manual_gate_control('open'))
        self.open_gate_btn.pack(fill=tk.X, pady=3)
        
        self.close_gate_btn = ttk.Button(control_frame, text="手动关闸", 
                                          command=lambda: self._manual_gate_control('close'))
        self.close_gate_btn.pack(fill=tk.X, pady=3)
        
        recent_frame = ttk.LabelFrame(right_frame, text="最近识别记录", padding="10")
        recent_frame.pack(fill=tk.BOTH, expand=True, pady=5)
        
        columns = ('plate', 'time', 'status')
        self.recent_tree = ttk.Treeview(recent_frame, columns=columns, show='headings', height=10)
        self.recent_tree.heading('plate', text='车牌')
        self.recent_tree.heading('time', text='时间')
        self.recent_tree.heading('status', text='状态')
        self.recent_tree.column('plate', width=80)
        self.recent_tree.column('time', width=120)
        self.recent_tree.column('status', width=60)
        
        scrollbar = ttk.Scrollbar(recent_frame, orient=tk.VERTICAL, command=self.recent_tree.yview)
        self.recent_tree.configure(yscrollcommand=scrollbar.set)
        
        self.recent_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        self.status_bar = ttk.Frame(self.root)
        self.status_bar.pack(fill=tk.X, side=tk.BOTTOM)
        
        self.system_status_label = ttk.Label(self.status_bar, text="系统就绪", relief=tk.SUNKEN, anchor=tk.W)
        self.system_status_label.pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        self.time_label = ttk.Label(self.status_bar, text="", relief=tk.SUNKEN, width=20)
        self.time_label.pack(side=tk.RIGHT)
        
        self._update_time()
    
    def _hide_admin_controls(self):
        pass
    
    def _update_time(self):
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.time_label.config(text=now)
        self.root.after(1000, self._update_time)
    
    def _update_status_bar(self):
        pending = len(self.alarm_system.get_pending_alarms(limit=100))
        if pending > 0:
            self.system_status_label.config(text=f"系统运行中 | 待处理预警: {pending}", foreground="red")
        else:
            self.system_status_label.config(text="系统运行中", foreground="green")
        
        self.root.after(5000, self._update_status_bar)
    
    def start_capture(self):
        try:
            self.cap = cv2.VideoCapture(CAMERA_CONFIG.get('camera_index', 0))
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAMERA_CONFIG.get('width', 1280))
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAMERA_CONFIG.get('height', 720))
            
            if not self.cap.isOpened():
                raise Exception("无法打开摄像头")
            
            self.is_running = True
            self.start_btn.config(state=tk.DISABLED)
            self.stop_btn.config(state=tk.NORMAL)
            
            self._update_frame()
            
        except Exception as e:
            messagebox.showerror("错误", f"启动摄像头失败: {str(e)}")
    
    def stop_capture(self):
        self.is_running = False
        self.auto_recognize_var.set(False)
        self.auto_recognize = False
        
        if self.cap is not None:
            self.cap.release()
            self.cap = None
        
        self.start_btn.config(state=tk.NORMAL)
        self.stop_btn.config(state=tk.DISABLED)
        self.video_label.config(text="摄像头未启动", font=("Arial", 14), foreground="gray")
    
    def _toggle_auto_recognize(self):
        self.auto_recognize = self.auto_recognize_var.get()
        if self.auto_recognize and not self.is_running:
            messagebox.showwarning("警告", "请先启动摄像头")
            self.auto_recognize_var.set(False)
            self.auto_recognize = False
    
    def _update_frame(self):
        if not self.is_running or self.cap is None:
            return
        
        ret, frame = self.cap.read()
        if ret:
            self.current_frame = frame.copy()
            
            light_status, brightness = self.preprocessor.detect_brightness(frame)
            if light_status == 'dark':
                self.brightness_label.config(text=f"光线: 较暗 ({brightness:.0f})", foreground="orange")
            elif light_status == 'bright':
                self.brightness_label.config(text=f"光线: 过亮 ({brightness:.0f})", foreground="orange")
            else:
                self.brightness_label.config(text=f"光线: 正常 ({brightness:.0f})", foreground="green")
            
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            frame_rgb = cv2.resize(frame_rgb, (640, 480))
            
            img = Image.fromarray(frame_rgb)
            imgtk = ImageTk.PhotoImage(image=img)
            
            self.video_label.imgtk = imgtk
            self.video_label.configure(image=imgtk)
        
        if self.is_running:
            self.root.after(30, self._update_frame)
    
    def manual_recognize(self):
        if self.current_frame is None:
            messagebox.showwarning("警告", "请先启动摄像头并获取画面")
            return
        
        self._do_recognition(self.current_frame)
    
    def _do_recognition(self, frame):
        plate_number, confidence, result_info = self.recognizer.recognize(frame, multi_scale=True)
        
        if plate_number:
            self.plate_label.config(text=plate_number)
            self.confidence_label.config(text=f"置信度: {confidence:.2%}")
            
            alarm_result = self.alarm_system.check_plate(plate_number, confidence)
            
            if alarm_result['alarm']:
                self.status_detail_label.config(text=f"状态: {alarm_result['type']}", foreground="red")
                record_status = '异常'
            else:
                self.status_detail_label.config(text="状态: 正常", foreground="green")
                record_status = '正常'
            
            gate_result = self.gate_controller.process_vehicle(
                plate_number=plate_number,
                confidence=confidence,
                operator=self.current_user['username']
            )
            
            if gate_result['allowed']:
                self._update_gate_status(True)
            
            record_id = self.db.add_recognition_record(
                plate_number=plate_number,
                confidence=confidence,
                operator=self.current_user['username'],
                status=record_status
            )
            
            self._add_to_recent_list(plate_number, record_status)
            
            return plate_number, confidence
        else:
            self.plate_label.config(text="--")
            self.confidence_label.config(text="置信度: --")
            self.status_detail_label.config(text="状态: 未识别到车牌", foreground="orange")
            return None, 0.0
    
    def _add_to_recent_list(self, plate_number, status):
        now = datetime.now().strftime("%H:%M:%S")
        
        tag = 'normal' if status == '正常' else 'alarm'
        
        self.recent_tree.insert('', 0, values=(plate_number, now, status), tags=(tag,))
        
        self.recent_tree.tag_configure('normal', foreground='green')
        self.recent_tree.tag_configure('alarm', foreground='red')
        
        children = self.recent_tree.get_children()
        if len(children) > 50:
            self.recent_tree.delete(children[-1])
    
    def _on_alarm_received(self, alarm_info):
        self.root.after(0, lambda: self._update_status_bar())
    
    def _update_gate_status(self, is_open):
        if is_open:
            self.gate_status_label.config(text="道闸: 打开", foreground="green")
        else:
            self.gate_status_label.config(text="道闸: 关闭", foreground="red")
    
    def _manual_gate_control(self, action):
        if action == 'open':
            result = self.gate_controller.open_gate(
                operator=self.current_user['username'],
                notes="手动开闸"
            )
            if result['success']:
                self._update_gate_status(True)
                messagebox.showinfo("成功", "道闸已打开")
            else:
                messagebox.showerror("失败", result['message'])
        else:
            result = self.gate_controller.close_gate(
                operator=self.current_user['username'],
                notes="手动关闸"
            )
            if result['success']:
                self._update_gate_status(False)
                messagebox.showinfo("成功", "道闸已关闭")
            else:
                messagebox.showerror("失败", result['message'])
    
    def _open_image_file(self):
        file_path = filedialog.askopenfilename(
            title="选择图片文件",
            filetypes=[("图片文件", "*.jpg *.jpeg *.png *.bmp")]
        )
        
        if file_path:
            image = cv2.imread(file_path)
            if image is not None:
                self.current_frame = image
                
                frame_rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
                frame_rgb = cv2.resize(frame_rgb, (640, 480))
                
                img = Image.fromarray(frame_rgb)
                imgtk = ImageTk.PhotoImage(image=img)
                
                self.video_label.imgtk = imgtk
                self.video_label.configure(image=imgtk)
                
                self._do_recognition(image)
            else:
                messagebox.showerror("错误", "无法读取图片文件")
    
    def _show_records_window(self):
        RecordsWindow(self.root, self.db, self.current_user)
    
    def _show_statistics_window(self):
        StatisticsWindow(self.root, self.db)
    
    def _show_blacklist_window(self):
        BlacklistWindow(self.root, self.db, self.current_user)
    
    def _show_whitelist_window(self):
        WhitelistWindow(self.root, self.db, self.current_user)
    
    def _show_pending_alarms(self):
        AlarmsWindow(self.root, self.db, self.alarm_system, self.current_user, handled=False)
    
    def _show_alarm_history(self):
        AlarmsWindow(self.root, self.db, self.alarm_system, self.current_user, handled=None)
    
    def _show_gate_status(self):
        status = self.gate_controller.get_status()
        messagebox.showinfo("道闸状态", 
            f"道闸状态:\n"
            f"  已启用: {'是' if status['enabled'] else '否'}\n"
            f"  当前状态: {'打开' if status['is_open'] else '关闭'}"
        )
    
    def _export_data(self):
        file_path = filedialog.asksaveasfilename(
            title="导出数据",
            defaultextension=".csv",
            filetypes=[("CSV文件", "*.csv")]
        )
        
        if file_path:
            success = self.db.export_records_to_csv(file_path)
            if success:
                messagebox.showinfo("成功", f"数据已导出到:\n{file_path}")
            else:
                messagebox.showwarning("警告", "没有数据可导出或导出失败")
    
    def _show_about(self):
        messagebox.showinfo("关于", 
            "车牌识别系统 v2.0\n"
            "智能交通管控与数据管理平台\n\n"
            "功能特性:\n"
            "- 高精度车牌识别 (PaddleOCR)\n"
            "- 图像预处理与增强\n"
            "- 黑白名单管理\n"
            "- 异常预警系统\n"
            "- 道闸控制联动\n"
            "- 数据统计与导出"
        )
    
    def on_closing(self):
        self.is_running = False
        if self.cap is not None:
            self.cap.release()
        self.root.destroy()


class RecordsWindow:
    def __init__(self, parent, db: DatabaseManager, user: dict):
        self.window = tk.Toplevel(parent)
        self.window.title("识别记录管理")
        self.window.geometry("1000x600")
        self.db = db
        self.user = user
        
        self._setup_ui()
        self._load_records()
    
    def _setup_ui(self):
        toolbar = ttk.Frame(self.window, padding="5")
        toolbar.pack(fill=tk.X)
        
        ttk.Label(toolbar, text="车牌搜索:").pack(side=tk.LEFT, padx=5)
        self.search_entry = ttk.Entry(toolbar, width=15)
        self.search_entry.pack(side=tk.LEFT, padx=5)
        
        search_btn = ttk.Button(toolbar, text="搜索", command=self._load_records)
        search_btn.pack(side=tk.LEFT, padx=5)
        
        clear_btn = ttk.Button(toolbar, text="清除", command=self._clear_search)
        clear_btn.pack(side=tk.LEFT, padx=5)
        
        ttk.Separator(toolbar, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=10)
        
        export_btn = ttk.Button(toolbar, text="导出CSV", command=self._export_records)
        export_btn.pack(side=tk.LEFT, padx=5)
        
        columns = ('id', 'plate', 'time', 'confidence', 'location', 'type', 'operator', 'status')
        self.tree = ttk.Treeview(self.window, columns=columns, show='headings')
        
        self.tree.heading('id', text='ID')
        self.tree.heading('plate', text='车牌号码')
        self.tree.heading('time', text='识别时间')
        self.tree.heading('confidence', text='置信度')
        self.tree.heading('location', text='位置')
        self.tree.heading('type', text='车牌类型')
        self.tree.heading('operator', text='操作员')
        self.tree.heading('status', text='状态')
        
        self.tree.column('id', width=50)
        self.tree.column('plate', width=100)
        self.tree.column('time', width=150)
        self.tree.column('confidence', width=80)
        self.tree.column('location', width=100)
        self.tree.column('type', width=80)
        self.tree.column('operator', width=80)
        self.tree.column('status', width=80)
        
        scrollbar_y = ttk.Scrollbar(self.window, orient=tk.VERTICAL, command=self.tree.yview)
        scrollbar_x = ttk.Scrollbar(self.window, orient=tk.HORIZONTAL, command=self.tree.xview)
        self.tree.configure(yscrollcommand=scrollbar_y.set, xscrollcommand=scrollbar_x.set)
        
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar_y.pack(side=tk.RIGHT, fill=tk.Y)
        scrollbar_x.pack(side=tk.BOTTOM, fill=tk.X)
    
    def _load_records(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        
        plate_filter = self.search_entry.get().strip() or None
        
        records = self.db.get_recognition_records(
            plate_number=plate_filter,
            limit=500
        )
        
        for record in records:
            confidence = f"{record['confidence']:.2%}" if record['confidence'] else "--"
            self.tree.insert('', tk.END, values=(
                record['id'],
                record['plate_number'],
                record['recognition_time'],
                confidence,
                record['location'],
                record['plate_type'],
                record['operator'] or '--',
                record['status']
            ))
    
    def _clear_search(self):
        self.search_entry.delete(0, tk.END)
        self._load_records()
    
    def _export_records(self):
        file_path = filedialog.asksaveasfilename(
            title="导出数据",
            defaultextension=".csv",
            filetypes=[("CSV文件", "*.csv")]
        )
        
        if file_path:
            plate_filter = self.search_entry.get().strip() or None
            success = self.db.export_records_to_csv(
                file_path,
                plate_number=plate_filter
            )
            if success:
                messagebox.showinfo("成功", f"数据已导出到:\n{file_path}")
            else:
                messagebox.showwarning("警告", "没有数据可导出")


class StatisticsWindow:
    def __init__(self, parent, db: DatabaseManager):
        self.window = tk.Toplevel(parent)
        self.window.title("数据统计分析")
        self.window.geometry("800x600")
        self.db = db
        
        self._setup_ui()
        self._load_statistics()
    
    def _setup_ui(self):
        main_frame = ttk.Frame(self.window, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        summary_frame = ttk.LabelFrame(main_frame, text="数据概览", padding="10")
        summary_frame.pack(fill=tk.X, pady=5)
        
        self.summary_labels = {}
        summary_items = [
            ('total', '近30天识别总量', '--'),
            ('unique', '近30天唯一车牌数', '--'),
            ('pending', '待处理预警数', '--'),
        ]
        
        for i, (key, label, default) in enumerate(summary_items):
            frame = ttk.Frame(summary_frame)
            frame.grid(row=0, column=i, padx=20, pady=5)
            
            ttk.Label(frame, text=label, font=("Arial", 10)).pack()
            self.summary_labels[key] = ttk.Label(frame, text=default, font=("Arial", 16, "bold"))
            self.summary_labels[key].pack()
        
        type_frame = ttk.LabelFrame(main_frame, text="车牌类型分布", padding="10")
        type_frame.pack(fill=tk.BOTH, expand=True, pady=5)
        
        columns = ('type', 'count')
        self.type_tree = ttk.Treeview(type_frame, columns=columns, show='headings', height=10)
        self.type_tree.heading('type', text='车牌类型')
        self.type_tree.heading('count', text='数量')
        self.type_tree.column('type', width=150)
        self.type_tree.column('count', width=100)
        
        scrollbar = ttk.Scrollbar(type_frame, orient=tk.VERTICAL, command=self.type_tree.yview)
        self.type_tree.configure(yscrollcommand=scrollbar.set)
        
        self.type_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        frequent_frame = ttk.LabelFrame(main_frame, text="高频车牌 (Top 10)", padding="10")
        frequent_frame.pack(fill=tk.BOTH, expand=True, pady=5)
        
        columns = ('plate', 'count')
        self.frequent_tree = ttk.Treeview(frequent_frame, columns=columns, show='headings', height=10)
        self.frequent_tree.heading('plate', text='车牌号码')
        self.frequent_tree.heading('count', text='出现次数')
        self.frequent_tree.column('plate', width=150)
        self.frequent_tree.column('count', width=100)
        
        scrollbar2 = ttk.Scrollbar(frequent_frame, orient=tk.VERTICAL, command=self.frequent_tree.yview)
        self.frequent_tree.configure(yscrollcommand=scrollbar2.set)
        
        self.frequent_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar2.pack(side=tk.RIGHT, fill=tk.Y)
        
        refresh_btn = ttk.Button(main_frame, text="刷新数据", command=self._load_statistics)
        refresh_btn.pack(pady=10)
    
    def _load_statistics(self):
        stats = self.db.get_statistics(days=30)
        
        self.summary_labels['total'].config(text=str(stats.get('total_recognitions', 0)))
        self.summary_labels['unique'].config(text=str(stats.get('unique_plates', 0)))
        self.summary_labels['pending'].config(text=str(stats.get('pending_alarms', 0)))
        
        for item in self.type_tree.get_children():
            self.type_tree.delete(item)
        
        for item in stats.get('plate_type_distribution', []):
            self.type_tree.insert('', tk.END, values=(item['type'] or '未知', item['count']))
        
        for item in self.frequent_tree.get_children():
            self.frequent_tree.delete(item)
        
        for item in stats.get('frequent_plates', []):
            self.frequent_tree.insert('', tk.END, values=(item['plate_number'], item['count']))


class BlacklistWindow:
    def __init__(self, parent, db: DatabaseManager, user: dict):
        self.window = tk.Toplevel(parent)
        self.window.title("黑名单管理")
        self.window.geometry("700x500")
        self.db = db
        self.user = user
        
        self._setup_ui()
        self._load_blacklist()
    
    def _setup_ui(self):
        toolbar = ttk.Frame(self.window, padding="5")
        toolbar.pack(fill=tk.X)
        
        add_btn = ttk.Button(toolbar, text="添加黑名单", command=self._add_blacklist)
        add_btn.pack(side=tk.LEFT, padx=5)
        
        remove_btn = ttk.Button(toolbar, text="移除选中", command=self._remove_selected)
        remove_btn.pack(side=tk.LEFT, padx=5)
        
        columns = ('id', 'plate', 'reason', 'added_time', 'added_by', 'is_active')
        self.tree = ttk.Treeview(self.window, columns=columns, show='headings')
        
        self.tree.heading('id', text='ID')
        self.tree.heading('plate', text='车牌号码')
        self.tree.heading('reason', text='原因')
        self.tree.heading('added_time', text='添加时间')
        self.tree.heading('added_by', text='添加人')
        self.tree.heading('is_active', text='状态')
        
        self.tree.column('id', width=50)
        self.tree.column('plate', width=100)
        self.tree.column('reason', width=150)
        self.tree.column('added_time', width=150)
        self.tree.column('added_by', width=80)
        self.tree.column('is_active', width=80)
        
        scrollbar = ttk.Scrollbar(self.window, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
    
    def _load_blacklist(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        
        blacklist = self.db.get_blacklist(is_active=None)
        
        for record in blacklist:
            status = "启用" if record['is_active'] else "禁用"
            self.tree.insert('', tk.END, values=(
                record['id'],
                record['plate_number'],
                record['reason'] or '--',
                record['added_time'],
                record['added_by'] or '--',
                status
            ))
    
    def _add_blacklist(self):
        add_window = tk.Toplevel(self.window)
        add_window.title("添加黑名单")
        add_window.geometry("350x250")
        
        ttk.Label(add_window, text="车牌号码:").pack(pady=5)
        plate_entry = ttk.Entry(add_window, width=20)
        plate_entry.pack(pady=5)
        
        ttk.Label(add_window, text="原因:").pack(pady=5)
        reason_entry = ttk.Entry(add_window, width=30)
        reason_entry.pack(pady=5)
        
        def do_add():
            plate = plate_entry.get().strip().upper()
            reason = reason_entry.get().strip()
            
            if not plate:
                messagebox.showwarning("警告", "请输入车牌号码")
                return
            
            self.db.add_to_blacklist(
                plate_number=plate,
                reason=reason,
                added_by=self.user['username']
            )
            
            messagebox.showinfo("成功", f"已添加车牌 {plate} 到黑名单")
            add_window.destroy()
            self._load_blacklist()
        
        ttk.Button(add_window, text="确认添加", command=do_add).pack(pady=20)
    
    def _remove_selected(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showwarning("警告", "请先选择要移除的记录")
            return
        
        if messagebox.askyesno("确认", "确定要移除选中的黑名单记录吗？"):
            for item in selected:
                values = self.tree.item(item, 'values')
                plate = values[1]
                self.db.remove_from_blacklist(plate)
            
            messagebox.showinfo("成功", "已移除选中的记录")
            self._load_blacklist()


class WhitelistWindow(BlacklistWindow):
    def __init__(self, parent, db: DatabaseManager, user: dict):
        self.window = tk.Toplevel(parent)
        self.window.title("白名单管理")
        self.window.geometry("800x500")
        self.db = db
        self.user = user
        
        self._setup_ui()
        self._load_whitelist()
    
    def _setup_ui(self):
        toolbar = ttk.Frame(self.window, padding="5")
        toolbar.pack(fill=tk.X)
        
        add_btn = ttk.Button(toolbar, text="添加白名单", command=self._add_whitelist)
        add_btn.pack(side=tk.LEFT, padx=5)
        
        remove_btn = ttk.Button(toolbar, text="移除选中", command=self._remove_selected)
        remove_btn.pack(side=tk.LEFT, padx=5)
        
        columns = ('id', 'plate', 'owner', 'phone', 'vehicle_type', 'valid_from', 'valid_to', 'is_active')
        self.tree = ttk.Treeview(self.window, columns=columns, show='headings')
        
        self.tree.heading('id', text='ID')
        self.tree.heading('plate', text='车牌号码')
        self.tree.heading('owner', text='车主')
        self.tree.heading('phone', text='电话')
        self.tree.heading('vehicle_type', text='车辆类型')
        self.tree.heading('valid_from', text='有效期起')
        self.tree.heading('valid_to', text='有效期止')
        self.tree.heading('is_active', text='状态')
        
        self.tree.column('id', width=40)
        self.tree.column('plate', width=100)
        self.tree.column('owner', width=80)
        self.tree.column('phone', width=100)
        self.tree.column('vehicle_type', width=80)
        self.tree.column('valid_from', width=120)
        self.tree.column('valid_to', width=120)
        self.tree.column('is_active', width=60)
        
        scrollbar = ttk.Scrollbar(self.window, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
    
    def _load_whitelist(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        
        whitelist = self.db.get_whitelist(is_active=None)
        
        for record in whitelist:
            status = "启用" if record['is_active'] else "禁用"
            self.tree.insert('', tk.END, values=(
                record['id'],
                record['plate_number'],
                record['owner_name'] or '--',
                record['phone'] or '--',
                record['vehicle_type'] or '--',
                record['valid_from'] or '--',
                record['valid_to'] or '永久',
                status
            ))
    
    def _add_whitelist(self):
        add_window = tk.Toplevel(self.window)
        add_window.title("添加白名单")
        add_window.geometry("400x350")
        
        ttk.Label(add_window, text="车牌号码:").pack(pady=2)
        plate_entry = ttk.Entry(add_window, width=20)
        plate_entry.pack(pady=2)
        
        ttk.Label(add_window, text="车主姓名:").pack(pady=2)
        owner_entry = ttk.Entry(add_window, width=20)
        owner_entry.pack(pady=2)
        
        ttk.Label(add_window, text="联系电话:").pack(pady=2)
        phone_entry = ttk.Entry(add_window, width=20)
        phone_entry.pack(pady=2)
        
        ttk.Label(add_window, text="车辆类型:").pack(pady=2)
        type_combo = ttk.Combobox(add_window, values=['小型汽车', '大型汽车', '新能源汽车', '其他'], width=17)
        type_combo.pack(pady=2)
        type_combo.set('小型汽车')
        
        def do_add():
            plate = plate_entry.get().strip().upper()
            owner = owner_entry.get().strip()
            phone = phone_entry.get().strip()
            vehicle_type = type_combo.get()
            
            if not plate:
                messagebox.showwarning("警告", "请输入车牌号码")
                return
            
            self.db.add_to_whitelist(
                plate_number=plate,
                owner_name=owner,
                phone=phone,
                vehicle_type=vehicle_type,
                added_by=self.user['username']
            )
            
            messagebox.showinfo("成功", f"已添加车牌 {plate} 到白名单")
            add_window.destroy()
            self._load_whitelist()
        
        ttk.Button(add_window, text="确认添加", command=do_add).pack(pady=20)
    
    def _remove_selected(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showwarning("警告", "请先选择要移除的记录")
            return
        
        if messagebox.askyesno("确认", "确定要移除选中的白名单记录吗？"):
            for item in selected:
                values = self.tree.item(item, 'values')
                plate = values[1]
                self.db.remove_from_whitelist(plate)
            
            messagebox.showinfo("成功", "已移除选中的记录")
            self._load_whitelist()


class AlarmsWindow:
    def __init__(self, parent, db: DatabaseManager, alarm_system: AlarmSystem, 
                 user: dict, handled: bool = None):
        self.window = tk.Toplevel(parent)
        self.window.title("预警管理")
        self.window.geometry("800x500")
        self.db = db
        self.alarm_system = alarm_system
        self.user = user
        self.handled = handled
        
        self._setup_ui()
        self._load_alarms()
    
    def _setup_ui(self):
        toolbar = ttk.Frame(self.window, padding="5")
        toolbar.pack(fill=tk.X)
        
        handle_btn = ttk.Button(toolbar, text="标记为已处理", command=self._handle_selected)
        handle_btn.pack(side=tk.LEFT, padx=5)
        
        refresh_btn = ttk.Button(toolbar, text="刷新", command=self._load_alarms)
        refresh_btn.pack(side=tk.LEFT, padx=5)
        
        columns = ('id', 'plate', 'type', 'time', 'description', 'handled', 'handled_by')
        self.tree = ttk.Treeview(self.window, columns=columns, show='headings')
        
        self.tree.heading('id', text='ID')
        self.tree.heading('plate', text='车牌号码')
        self.tree.heading('type', text='告警类型')
        self.tree.heading('time', text='告警时间')
        self.tree.heading('description', text='描述')
        self.tree.heading('handled', text='状态')
        self.tree.heading('handled_by', text='处理人')
        
        self.tree.column('id', width=50)
        self.tree.column('plate', width=100)
        self.tree.column('type', width=100)
        self.tree.column('time', width=150)
        self.tree.column('description', width=200)
        self.tree.column('handled', width=80)
        self.tree.column('handled_by', width=80)
        
        scrollbar = ttk.Scrollbar(self.window, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
    
    def _load_alarms(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        
        alarms = self.db.get_alarm_records(handled=self.handled, limit=500)
        
        for record in alarms:
            status = "已处理" if record['handled'] else "未处理"
            self.tree.insert('', tk.END, values=(
                record['id'],
                record['plate_number'],
                record['alarm_type'],
                record['alarm_time'],
                record['description'] or '--',
                status,
                record['handled_by'] or '--'
            ), tags=('handled' if record['handled'] else 'unhandled',))
        
        self.tree.tag_configure('unhandled', foreground='red')
        self.tree.tag_configure('handled', foreground='gray')
    
    def _handle_selected(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showwarning("警告", "请先选择要处理的告警")
            return
        
        for item in selected:
            values = self.tree.item(item, 'values')
            alarm_id = int(values[0])
            self.alarm_system.handle_alarm(alarm_id, self.user['username'])
        
        messagebox.showinfo("成功", "已标记为已处理")
        self._load_alarms()


def main():
    root = tk.Tk()
    
    db = DatabaseManager()
    
    def on_login_success(user):
        login_window.root.withdraw()
        main_window = tk.Toplevel()
        app = AdvancedPlateSystem(main_window, user)
        main_window.protocol("WM_DELETE_WINDOW", app.on_closing)
        
        def on_main_close():
            app.on_closing()
            root.quit()
        
        main_window.protocol("WM_DELETE_WINDOW", on_main_close)
    
    login_window = LoginWindow(root, db, on_login_success)
    
    root.mainloop()


if __name__ == "__main__":
    main()
