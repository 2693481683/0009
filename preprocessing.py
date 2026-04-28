import cv2
import numpy as np
from config import PREPROCESSING_CONFIG


class ImagePreprocessor:
    def __init__(self):
        self.denoise_strength = PREPROCESSING_CONFIG.get('denoise_strength', 10)
        self.sharpen_kernel = PREPROCESSING_CONFIG.get('sharpen_kernel', 
            np.array([[-1, -1, -1], [-1, 9, -1], [-1, -1, -1]]))
    
    def preprocess(self, image, enhance=True):
        if len(image.shape) == 3:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        else:
            gray = image.copy()
        
        if enhance:
            gray = self._adaptive_light_correction(gray)
            gray = self._denoise(gray)
            gray = self._sharpen(gray)
        
        return gray
    
    def _adaptive_light_correction(self, gray):
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        enhanced = clahe.apply(gray)
        
        gamma = self._estimate_gamma(gray)
        enhanced = self._gamma_correction(enhanced, gamma)
        
        return enhanced
    
    def _estimate_gamma(self, gray):
        mean_brightness = np.mean(gray)
        if mean_brightness < 80:
            return 0.5
        elif mean_brightness > 180:
            return 2.0
        else:
            return 1.0
    
    def _gamma_correction(self, image, gamma):
        inv_gamma = 1.0 / gamma
        table = np.array([((i / 255.0) ** inv_gamma) * 255
                          for i in np.arange(0, 256)]).astype("uint8")
        return cv2.LUT(image, table)
    
    def _denoise(self, gray):
        denoised = cv2.fastNlMeansDenoising(gray, None, 
                                              h=self.denoise_strength,
                                              templateWindowSize=7,
                                              searchWindowSize=21)
        return denoised
    
    def _sharpen(self, gray):
        sharpened = cv2.filter2D(gray, -1, self.sharpen_kernel)
        return sharpened
    
    def correct_skew(self, plate_image):
        if len(plate_image.shape) == 3:
            gray = cv2.cvtColor(plate_image, cv2.COLOR_BGR2GRAY)
        else:
            gray = plate_image.copy()
        
        _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
        
        coords = np.column_stack(np.where(binary > 0))
        if len(coords) < 10:
            return plate_image
        
        angle = cv2.minAreaRect(coords)[-1]
        
        if angle < -45:
            angle = -(90 + angle)
        else:
            angle = -angle
        
        if abs(angle) < 0.5:
            return plate_image
        
        (h, w) = gray.shape[:2]
        center = (w // 2, h // 2)
        M = cv2.getRotationMatrix2D(center, angle, 1.0)
        
        rotated = cv2.warpAffine(plate_image, M, (w, h),
                                  flags=cv2.INTER_CUBIC,
                                  borderMode=cv2.BORDER_REPLICATE)
        
        return rotated
    
    def deblur(self, image, kernel_size=5):
        if len(image.shape) == 3:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        else:
            gray = image.copy()
        
        psf = np.ones((kernel_size, kernel_size)) / (kernel_size * kernel_size)
        
        gray = gray.astype(np.float64)
        
        deblurred = self._wiener_deconv(gray, psf, K=0.01)
        
        deblurred = cv2.normalize(deblurred, None, 0, 255, cv2.NORM_MINMAX)
        deblurred = deblurred.astype(np.uint8)
        
        if len(image.shape) == 3:
            deblurred = cv2.cvtColor(deblurred, cv2.COLOR_GRAY2BGR)
        
        return deblurred
    
    def _wiener_deconv(self, image, psf, K=0.01):
        rows, cols = image.shape
        
        psf_padded = np.zeros((rows, cols))
        psf_padded[:psf.shape[0], :psf.shape[1]] = psf
        
        psf_padded = np.roll(psf_padded, -psf.shape[0]//2, axis=0)
        psf_padded = np.roll(psf_padded, -psf.shape[1]//2, axis=1)
        
        image_fft = np.fft.fft2(image)
        psf_fft = np.fft.fft2(psf_padded)
        
        psf_fft_conj = np.conj(psf_fft)
        denominator = psf_fft * psf_fft_conj + K
        
        deconv_fft = image_fft * psf_fft_conj / denominator
        deconv = np.fft.ifft2(deconv_fft)
        
        return np.abs(deconv)
    
    def enhance_plate(self, plate_image):
        plate_image = self.correct_skew(plate_image)
        
        if len(plate_image.shape) == 3:
            gray = cv2.cvtColor(plate_image, cv2.COLOR_BGR2GRAY)
        else:
            gray = plate_image.copy()
        
        gray = self._adaptive_light_correction(gray)
        
        _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
        
        kernel = np.ones((2, 2), np.uint8)
        binary = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel)
        binary = cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel)
        
        return binary, gray
    
    def detect_brightness(self, image):
        if len(image.shape) == 3:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        else:
            gray = image
        
        brightness = np.mean(gray)
        
        if brightness < 60:
            return 'dark', brightness
        elif brightness > 200:
            return 'bright', brightness
        else:
            return 'normal', brightness
    
    def multi_scale_detection(self, image, scales=[0.5, 1.0, 1.5, 2.0]):
        pyramids = []
        for scale in scales:
            if scale == 1.0:
                pyramids.append((image, scale))
            else:
                resized = cv2.resize(image, None, fx=scale, fy=scale,
                                     interpolation=cv2.INTER_CUBIC if scale > 1.0 else cv2.INTER_AREA)
                pyramids.append((resized, scale))
        return pyramids
    
    def preprocess_for_ocr(self, plate_image):
        enhanced_bin, enhanced_gray = self.enhance_plate(plate_image)
        
        _, binary = cv2.threshold(enhanced_gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        binary_inv = cv2.bitwise_not(binary)
        
        white_count = cv2.countNonZero(binary)
        white_count_inv = cv2.countNonZero(binary_inv)
        
        if white_count_inv > white_count:
            final_binary = binary_inv
        else:
            final_binary = binary
        
        return final_binary, enhanced_gray
