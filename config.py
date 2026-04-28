import os
import numpy as np

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DATABASE_CONFIG = {
    'db_path': os.path.join(BASE_DIR, 'plate_system.db'),
}

CAMERA_CONFIG = {
    'camera_index': 0,
    'width': 1280,
    'height': 720,
    'fps': 30,
}

RECOGNITION_CONFIG = {
    'min_plate_width': 100,
    'min_plate_height': 30,
    'aspect_ratio_min': 2.0,
    'aspect_ratio_max': 5.5,
    'confidence_threshold': 0.7,
    'auto_recognition_interval': 3000,
}

PREPROCESSING_CONFIG = {
    'denoise_strength': 10,
    'sharpen_kernel': np.array([[-1, -1, -1],
                                  [-1,  9, -1],
                                  [-1, -1, -1]]),
}

PERMISSION_CONFIG = {
    'admin_username': 'admin',
    'admin_password': 'admin123',
    'operator_username': 'operator',
    'operator_password': 'operator123',
}

ALARM_CONFIG = {
    'enable_alarm': True,
    'alarm_sound': True,
    'alarm_popup': True,
}

GATE_CONFIG = {
    'enable_gate': False,
    'gate_open_duration': 5000,
}
