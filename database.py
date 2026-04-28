import sqlite3
import os
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Tuple
import json
from config import DATABASE_CONFIG, PERMISSION_CONFIG


class DatabaseManager:
    def __init__(self, db_path=None):
        if db_path is None:
            db_path = DATABASE_CONFIG['db_path']
        self.db_path = db_path
        self._init_database()
    
    def _get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def _init_database(self):
        conn = self._get_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS recognition_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                plate_number TEXT NOT NULL,
                recognition_time TIMESTAMP NOT NULL,
                confidence REAL DEFAULT 0.0,
                location TEXT DEFAULT '默认位置',
                plate_type TEXT DEFAULT '蓝牌',
                image_path TEXT,
                operator TEXT,
                status TEXT DEFAULT '正常',
                notes TEXT
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS blacklist (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                plate_number TEXT NOT NULL UNIQUE,
                reason TEXT,
                added_time TIMESTAMP NOT NULL,
                added_by TEXT,
                is_active INTEGER DEFAULT 1,
                expires_at TIMESTAMP
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS whitelist (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                plate_number TEXT NOT NULL UNIQUE,
                owner_name TEXT,
                phone TEXT,
                vehicle_type TEXT,
                valid_from TIMESTAMP,
                valid_to TIMESTAMP,
                added_time TIMESTAMP NOT NULL,
                added_by TEXT,
                is_active INTEGER DEFAULT 1
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS alarm_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                plate_number TEXT NOT NULL,
                alarm_type TEXT NOT NULL,
                alarm_time TIMESTAMP NOT NULL,
                description TEXT,
                handled INTEGER DEFAULT 0,
                handled_by TEXT,
                handled_time TIMESTAMP,
                notes TEXT
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password TEXT NOT NULL,
                role TEXT NOT NULL,
                real_name TEXT,
                phone TEXT,
                created_time TIMESTAMP NOT NULL,
                last_login TIMESTAMP,
                is_active INTEGER DEFAULT 1
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS gate_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                plate_number TEXT,
                action TEXT NOT NULL,
                action_time TIMESTAMP NOT NULL,
                operator TEXT,
                result TEXT,
                notes TEXT
            )
        ''')
        
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_plate_number ON recognition_records(plate_number)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_recognition_time ON recognition_records(recognition_time)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_blacklist_plate ON blacklist(plate_number)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_whitelist_plate ON whitelist(plate_number)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_username ON users(username)')
        
        self._init_default_users(cursor)
        
        conn.commit()
        conn.close()
    
    def _init_default_users(self, cursor):
        cursor.execute('SELECT COUNT(*) FROM users')
        if cursor.fetchone()[0] == 0:
            now = datetime.now().isoformat()
            
            cursor.execute('''
                INSERT INTO users (username, password, role, real_name, created_time, is_active)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (
                PERMISSION_CONFIG['admin_username'],
                PERMISSION_CONFIG['admin_password'],
                'admin',
                '系统管理员',
                now,
                1
            ))
            
            cursor.execute('''
                INSERT INTO users (username, password, role, real_name, created_time, is_active)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (
                PERMISSION_CONFIG['operator_username'],
                PERMISSION_CONFIG['operator_password'],
                'operator',
                '操作员',
                now,
                1
            ))
    
    def verify_user(self, username, password):
        conn = self._get_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT id, username, role, real_name, is_active 
            FROM users 
            WHERE username = ? AND password = ? AND is_active = 1
        ''', (username, password))
        
        user = cursor.fetchone()
        conn.close()
        
        if user:
            return {
                'id': user['id'],
                'username': user['username'],
                'role': user['role'],
                'real_name': user['real_name'],
                'is_active': user['is_active']
            }
        return None
    
    def update_last_login(self, user_id):
        conn = self._get_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            UPDATE users SET last_login = ? WHERE id = ?
        ''', (datetime.now().isoformat(), user_id))
        
        conn.commit()
        conn.close()
    
    def add_recognition_record(self, plate_number: str, confidence: float = 0.0,
                                location: str = '默认位置', plate_type: str = '蓝牌',
                                image_path: str = None, operator: str = None,
                                status: str = '正常', notes: str = None) -> int:
        conn = self._get_connection()
        cursor = conn.cursor()
        
        now = datetime.now().isoformat()
        
        cursor.execute('''
            INSERT INTO recognition_records 
            (plate_number, recognition_time, confidence, location, plate_type, 
             image_path, operator, status, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (plate_number, now, confidence, location, plate_type,
              image_path, operator, status, notes))
        
        record_id = cursor.lastrowid
        conn.commit()
        conn.close()
        
        return record_id
    
    def get_recognition_records(self, plate_number: str = None,
                                 start_time: datetime = None,
                                 end_time: datetime = None,
                                 status: str = None,
                                 limit: int = 100,
                                 offset: int = 0) -> List[Dict]:
        conn = self._get_connection()
        cursor = conn.cursor()
        
        query = 'SELECT * FROM recognition_records WHERE 1=1'
        params = []
        
        if plate_number:
            query += ' AND plate_number LIKE ?'
            params.append(f'%{plate_number}%')
        
        if start_time:
            query += ' AND recognition_time >= ?'
            params.append(start_time.isoformat())
        
        if end_time:
            query += ' AND recognition_time <= ?'
            params.append(end_time.isoformat())
        
        if status:
            query += ' AND status = ?'
            params.append(status)
        
        query += ' ORDER BY recognition_time DESC LIMIT ? OFFSET ?'
        params.extend([limit, offset])
        
        cursor.execute(query, params)
        rows = cursor.fetchall()
        conn.close()
        
        return [dict(row) for row in rows]
    
    def get_record_count(self, plate_number: str = None,
                          start_time: datetime = None,
                          end_time: datetime = None,
                          status: str = None) -> int:
        conn = self._get_connection()
        cursor = conn.cursor()
        
        query = 'SELECT COUNT(*) FROM recognition_records WHERE 1=1'
        params = []
        
        if plate_number:
            query += ' AND plate_number LIKE ?'
            params.append(f'%{plate_number}%')
        
        if start_time:
            query += ' AND recognition_time >= ?'
            params.append(start_time.isoformat())
        
        if end_time:
            query += ' AND recognition_time <= ?'
            params.append(end_time.isoformat())
        
        if status:
            query += ' AND status = ?'
            params.append(status)
        
        cursor.execute(query, params)
        count = cursor.fetchone()[0]
        conn.close()
        
        return count
    
    def is_blacklisted(self, plate_number: str) -> Tuple[bool, Optional[Dict]]:
        conn = self._get_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT * FROM blacklist 
            WHERE plate_number = ? AND is_active = 1
            AND (expires_at IS NULL OR expires_at > ?)
        ''', (plate_number, datetime.now().isoformat()))
        
        record = cursor.fetchone()
        conn.close()
        
        if record:
            return True, dict(record)
        return False, None
    
    def add_to_blacklist(self, plate_number: str, reason: str = None,
                          added_by: str = None, expires_at: datetime = None) -> int:
        conn = self._get_connection()
        cursor = conn.cursor()
        
        now = datetime.now().isoformat()
        expires_str = expires_at.isoformat() if expires_at else None
        
        try:
            cursor.execute('''
                INSERT INTO blacklist 
                (plate_number, reason, added_time, added_by, is_active, expires_at)
                VALUES (?, ?, ?, ?, 1, ?)
            ''', (plate_number, reason, now, added_by, expires_str))
            
            record_id = cursor.lastrowid
            conn.commit()
            conn.close()
            return record_id
        except sqlite3.IntegrityError:
            cursor.execute('''
                UPDATE blacklist SET is_active = 1, reason = ?, added_by = ?, expires_at = ?
                WHERE plate_number = ?
            ''', (reason, added_by, expires_str, plate_number))
            conn.commit()
            conn.close()
            return -1
    
    def remove_from_blacklist(self, plate_number: str) -> bool:
        conn = self._get_connection()
        cursor = conn.cursor()
        
        cursor.execute('UPDATE blacklist SET is_active = 0 WHERE plate_number = ?', (plate_number,))
        affected = cursor.rowcount
        conn.commit()
        conn.close()
        
        return affected > 0
    
    def get_blacklist(self, is_active: bool = None) -> List[Dict]:
        conn = self._get_connection()
        cursor = conn.cursor()
        
        query = 'SELECT * FROM blacklist WHERE 1=1'
        params = []
        
        if is_active is not None:
            query += ' AND is_active = ?'
            params.append(1 if is_active else 0)
        
        query += ' ORDER BY added_time DESC'
        
        cursor.execute(query, params)
        rows = cursor.fetchall()
        conn.close()
        
        return [dict(row) for row in rows]
    
    def is_whitelisted(self, plate_number: str) -> Tuple[bool, Optional[Dict]]:
        conn = self._get_connection()
        cursor = conn.cursor()
        
        now = datetime.now().isoformat()
        
        cursor.execute('''
            SELECT * FROM whitelist 
            WHERE plate_number = ? AND is_active = 1
            AND (valid_from IS NULL OR valid_from <= ?)
            AND (valid_to IS NULL OR valid_to > ?)
        ''', (plate_number, now, now))
        
        record = cursor.fetchone()
        conn.close()
        
        if record:
            return True, dict(record)
        return False, None
    
    def add_to_whitelist(self, plate_number: str, owner_name: str = None,
                          phone: str = None, vehicle_type: str = None,
                          valid_from: datetime = None, valid_to: datetime = None,
                          added_by: str = None) -> int:
        conn = self._get_connection()
        cursor = conn.cursor()
        
        now = datetime.now().isoformat()
        valid_from_str = valid_from.isoformat() if valid_from else None
        valid_to_str = valid_to.isoformat() if valid_to else None
        
        try:
            cursor.execute('''
                INSERT INTO whitelist 
                (plate_number, owner_name, phone, vehicle_type, 
                 valid_from, valid_to, added_time, added_by, is_active)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)
            ''', (plate_number, owner_name, phone, vehicle_type,
                  valid_from_str, valid_to_str, now, added_by))
            
            record_id = cursor.lastrowid
            conn.commit()
            conn.close()
            return record_id
        except sqlite3.IntegrityError:
            cursor.execute('''
                UPDATE whitelist SET 
                    owner_name = ?, phone = ?, vehicle_type = ?,
                    valid_from = ?, valid_to = ?, added_by = ?, is_active = 1
                WHERE plate_number = ?
            ''', (owner_name, phone, vehicle_type, valid_from_str, valid_to_str, added_by, plate_number))
            conn.commit()
            conn.close()
            return -1
    
    def remove_from_whitelist(self, plate_number: str) -> bool:
        conn = self._get_connection()
        cursor = conn.cursor()
        
        cursor.execute('UPDATE whitelist SET is_active = 0 WHERE plate_number = ?', (plate_number,))
        affected = cursor.rowcount
        conn.commit()
        conn.close()
        
        return affected > 0
    
    def get_whitelist(self, is_active: bool = None) -> List[Dict]:
        conn = self._get_connection()
        cursor = conn.cursor()
        
        query = 'SELECT * FROM whitelist WHERE 1=1'
        params = []
        
        if is_active is not None:
            query += ' AND is_active = ?'
            params.append(1 if is_active else 0)
        
        query += ' ORDER BY added_time DESC'
        
        cursor.execute(query, params)
        rows = cursor.fetchall()
        conn.close()
        
        return [dict(row) for row in rows]
    
    def add_alarm_record(self, plate_number: str, alarm_type: str,
                         description: str = None, notes: str = None) -> int:
        conn = self._get_connection()
        cursor = conn.cursor()
        
        now = datetime.now().isoformat()
        
        cursor.execute('''
            INSERT INTO alarm_records 
            (plate_number, alarm_type, alarm_time, description, handled, notes)
            VALUES (?, ?, ?, ?, 0, ?)
        ''', (plate_number, alarm_type, now, description, notes))
        
        record_id = cursor.lastrowid
        conn.commit()
        conn.close()
        
        return record_id
    
    def get_alarm_records(self, handled: bool = None, limit: int = 100) -> List[Dict]:
        conn = self._get_connection()
        cursor = conn.cursor()
        
        query = 'SELECT * FROM alarm_records WHERE 1=1'
        params = []
        
        if handled is not None:
            query += ' AND handled = ?'
            params.append(1 if handled else 0)
        
        query += ' ORDER BY alarm_time DESC LIMIT ?'
        params.append(limit)
        
        cursor.execute(query, params)
        rows = cursor.fetchall()
        conn.close()
        
        return [dict(row) for row in rows]
    
    def handle_alarm(self, alarm_id: int, handled_by: str, notes: str = None) -> bool:
        conn = self._get_connection()
        cursor = conn.cursor()
        
        now = datetime.now().isoformat()
        
        cursor.execute('''
            UPDATE alarm_records 
            SET handled = 1, handled_by = ?, handled_time = ?, notes = ?
            WHERE id = ?
        ''', (handled_by, now, notes, alarm_id))
        
        affected = cursor.rowcount
        conn.commit()
        conn.close()
        
        return affected > 0
    
    def add_gate_log(self, plate_number: str, action: str,
                     operator: str = None, result: str = '成功',
                     notes: str = None) -> int:
        conn = self._get_connection()
        cursor = conn.cursor()
        
        now = datetime.now().isoformat()
        
        cursor.execute('''
            INSERT INTO gate_logs 
            (plate_number, action, action_time, operator, result, notes)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (plate_number, action, now, operator, result, notes))
        
        record_id = cursor.lastrowid
        conn.commit()
        conn.close()
        
        return record_id
    
    def get_statistics(self, days: int = 30) -> Dict:
        conn = self._get_connection()
        cursor = conn.cursor()
        
        end_time = datetime.now()
        start_time = end_time - timedelta(days=days)
        
        stats = {}
        
        cursor.execute('''
            SELECT COUNT(*) FROM recognition_records 
            WHERE recognition_time >= ?
        ''', (start_time.isoformat(),))
        stats['total_recognitions'] = cursor.fetchone()[0]
        
        cursor.execute('''
            SELECT COUNT(DISTINCT plate_number) FROM recognition_records 
            WHERE recognition_time >= ?
        ''', (start_time.isoformat(),))
        stats['unique_plates'] = cursor.fetchone()[0]
        
        cursor.execute('''
            SELECT strftime('%Y-%m-%d', recognition_time) as date, COUNT(*) as count
            FROM recognition_records 
            WHERE recognition_time >= ?
            GROUP BY strftime('%Y-%m-%d', recognition_time)
            ORDER BY date
        ''', (start_time.isoformat(),))
        daily_stats = cursor.fetchall()
        stats['daily_recognitions'] = [{'date': row['date'], 'count': row['count']} for row in daily_stats]
        
        cursor.execute('''
            SELECT plate_type, COUNT(*) as count
            FROM recognition_records 
            WHERE recognition_time >= ?
            GROUP BY plate_type
        ''', (start_time.isoformat(),))
        type_stats = cursor.fetchall()
        stats['plate_type_distribution'] = [{'type': row['plate_type'], 'count': row['count']} for row in type_stats]
        
        cursor.execute('''
            SELECT plate_number, COUNT(*) as count
            FROM recognition_records 
            WHERE recognition_time >= ?
            GROUP BY plate_number
            ORDER BY count DESC
            LIMIT 10
        ''', (start_time.isoformat(),))
        frequent_plates = cursor.fetchall()
        stats['frequent_plates'] = [{'plate_number': row['plate_number'], 'count': row['count']} for row in frequent_plates]
        
        cursor.execute('SELECT COUNT(*) FROM alarm_records WHERE handled = 0')
        stats['pending_alarms'] = cursor.fetchone()[0]
        
        conn.close()
        
        return stats
    
    def export_records_to_csv(self, file_path: str,
                               plate_number: str = None,
                               start_time: datetime = None,
                               end_time: datetime = None) -> bool:
        import csv
        
        records = self.get_recognition_records(
            plate_number=plate_number,
            start_time=start_time,
            end_time=end_time,
            limit=10000
        )
        
        if not records:
            return False
        
        try:
            with open(file_path, 'w', newline='', encoding='utf-8-sig') as f:
                if records:
                    fieldnames = list(records[0].keys())
                    writer = csv.DictWriter(f, fieldnames=fieldnames)
                    writer.writeheader()
                    writer.writerows(records)
            return True
        except Exception as e:
            print(f"导出CSV失败: {e}")
            return False
