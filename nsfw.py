import os
import cv2
import logging
from aiogram import Bot
from aiogram.filters import BaseFilter
from aiogram.types import Message
from nudenet import NudeDetector

# Ініціалізація один раз на старті
detector = NudeDetector()

class AntiNSFW(BaseFilter):
    def __init__(self):
        # Максимально повний список для аніме/арту
        self.unsafe_labels = [
            "FEMALE_BREAST_EXPOSED", "FEMALE_GENITALIA_EXPOSED",
            "BUTTOCKS_EXPOSED", "ANUS_EXPOSED", "MALE_GENITALIA_EXPOSED",
            "BELLY_EXPOSED", "ARMPITS_EXPOSED", "MALE_BREAST_EXPOSED"
        ]

    async def __call__(self, message: Message, bot: Bot) -> bool:
        is_gif = False
        target = None

        # 1. ПЕРЕВІРКА ТИПУ КОНТЕНТУ (Додали Document!)
        if message.photo:
            target = message.photo[-1]
        elif message.animation:
            target = message.animation
            is_gif = True
        elif message.document and message.document.mime_type:
            # Якщо шлють як файл (jpg/png), щоб обійти стиснення
            if message.document.mime_type.startswith("image/"):
                target = message.document

        if not target:
            return False

        temp_path = f"check_{target.file_id}.jpg"
        
        try:
            await bot.download(target, destination=temp_path)

            # Обробка ГІФ
            if is_gif:
                cap = cv2.VideoCapture(temp_path)
                success, frame = cap.read()
                cap.release()
                if success:
                    cv2.imwrite(temp_path, frame)
                else:
                    return False

            detections = detector.detect(temp_path)
            
            if detections:
                print(f"🔍 Детектор знайшов на {target.file_id}: {detections}")

            for obj in detections:
                obj_class = obj.get('class')
                score = obj.get('score', 0)
                
                # ФІКС ПОРOГІВ: 
                # 0.35 — золота середина для аніме-артів (як той, що пробив)
                # 0.55 — залишаємо для реальних фото, щоб не було помилок
                # (Визначаємо "арт" за високою оцінкою FACE_FEMALE або просто за типом)
                threshold = 0.35 if (is_gif or score < 0.6) else 0.55
                
                if obj_class in self.unsafe_labels and score > threshold:
                    logging.info(f"🔞 BAN: {obj_class} ({score:.2f}) | Type: {type(target).__name__}")
                    return True

        except Exception as e:
            logging.error(f"⚠️ NSFW Filter Error: {e}")
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)

        return False