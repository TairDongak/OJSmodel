# -*- coding: utf-8 -*-
# import requests
import json
from transitions import Machine

# --- НАСТРОЙКИ ---
BASE_URL = "http://localhost:3000"
LOGIN_URL = f"{BASE_URL}/rest/user/login"
# Обратите внимание: ID товара (Product ID) = 1 (обычно это сок), можно менять
ADD_TO_CART_URL = f"{BASE_URL}/api/BasketItems/" 

class JuiceShopEFSM:
    """
    Класс, реализующий Расширенный Конечный Автомат (EFSM)
    для тестирования бизнес-логики корзины.
    """
    
    # Состояния автомата
    states = ['start', 'authenticated', 'basket_not_empty', 'coupon_applied', 'checkout_error']

    def __init__(self, email, password):
        self.email = email
        self.password = password
        self.session = requests.Session() # Сессия сохраняет куки
        self.token = None
        self.basket_id = None # Мы узнаем его динамически
        
        # Инициализация автомата
        self.machine = Machine(model=self, states=JuiceShopEFSM.states, initial='start')
        
        # --- ОПРЕДЕЛЕНИЕ ПЕРЕХОДОВ ---
        
        # 1. Вход в систему: из 'start' в 'authenticated'
        self.machine.add_transition(trigger='login', source='start', dest='authenticated', after='_do_login')
        
        # 2. Добавление товара: из 'authenticated' в 'basket_not_empty'
        self.machine.add_transition(trigger='add_item', source='authenticated', dest='basket_not_empty', after='_do_add_item')
        
        # 3. Применение купона: из 'basket_not_empty' в 'coupon_applied' (если успешно) или 'checkout_error' (если ошибка)
        # Здесь мы используем логику EFSM: переход зависит от реакции сервера
        self.machine.add_transition(trigger='apply_coupon', source='basket_not_empty', dest='coupon_applied', 
                                    conditions='_is_coupon_valid', after='_do_apply_coupon')
        
        # Альтернативный переход, если купон неверный (возврат в то же состояние или ошибка)
        self.machine.add_transition(trigger='apply_coupon', source='basket_not_empty', dest='basket_not_empty', 
                                    unless='_is_coupon_valid', after='_log_invalid_coupon')

    # --- РЕАЛИЗАЦИЯ ДЕЙСТВИЙ (ACTIONS) ---

    def _do_login(self):
        payload = {"email": self.email, "password": self.password}
        response = self.session.post(LOGIN_URL, json=payload)
        
        if response.status_code == 200:
            data = response.json()
            # Самое важное: сохраняем токен авторизации (Bearer Token)
            self.token = data['authentication']['token']
            # Сохраняем Basket ID (обычно он приходит в ответе логина в поле bid)
            self.basket_id = data['authentication']['bid']
            
            # Обновляем заголовки сессии, чтобы все будущие запросы были "подписаны"
            self.session.headers.update({'Authorization': f'Bearer {self.token}'})
            print(f"[SUCCESS] Логин успешен. Token получен. Basket ID: {self.basket_id}")
        else:
            print(f"[ERROR] Ошибка входа: {response.text}")

    def _do_add_item(self):
        # Добавляем Apple Juice (ID 1) в количестве 1 шт
        payload = {"ProductId": 1, "BasketId": str(self.basket_id), "quantity": 1, "detail": True}
        response = self.session.post(ADD_TO_CART_URL, json=payload)
        
        if response.status_code == 200:
            print("[SUCCESS] Товар добавлен в корзину.")
            # Тут мы могли бы вытащить ID элемента корзины (тот самый 16 из вашего примера),
            # если бы хотели потом менять количество.
        else:
            print(f"[ERROR] Не удалось добавить товар: {response.text}")

    # Переменная для хранения результата проверки купона
    last_coupon_success = False

    def _is_coupon_valid(self):
        return self.last_coupon_success

    def _do_apply_coupon(self, coupon_code):
        print("[STATE] Переход в состояние: Купон применен")

    def try_apply_coupon(self, coupon_code):
        """
        Это внешняя функция, которая пробует применить купон 
        и решает, какой переход совершить в автомате.
        """
        # Формируем URL динамически, как вы и нашли: /rest/basket/{id}/coupon/{code}
        # Внимание: кодируем купон, чтобы спецсимволы не сломали URL
        from urllib.parse import quote
        safe_code = quote(coupon_code)
        
        url = f"{BASE_URL}/rest/basket/{self.basket_id}/coupon/{safe_code}"
        
        print(f"[ACTION] Пробуем купон: {coupon_code} по адресу {url}")
        
        # Обратите внимание: метод PUT, как вы и нашли
        response = self.session.put(url)
        
        if response.status_code == 200:
            print(f"[API] Купон {coupon_code} валиден! Скидка применена.")
            self.last_coupon_success = True
        else:
            print(f"[API] Купон {coupon_code} не сработал. Код ответа: {response.status_code}")
            # Обычно 404 - не найден, 400 - невалиден
            self.last_coupon_success = False
        
        # Запускаем переход автомата
        self.trigger('apply_coupon', coupon_code)

    def _log_invalid_coupon(self, coupon_code):
         print(f"[STATE] Купон не сработал. Остаемся в состоянии 'basket_not_empty'")

# --- ЗАПУСК ТЕСТА ---
if __name__ == "__main__":
    # 1. Создаем модель (введите актуальные логин/пароль)
    # Если вы регистрировали demo@demo.com - оставьте как есть
    tester = JuiceShopEFSM("demo@demo.com", "demo123") 
    
    print(f"Начальное состояние: {tester.state}")
    
    # 2. Логинимся
    tester.login()
    print(f"Состояние после логина: {tester.state}")
    
    # 3. Добавляем товар
    tester.add_item()
    print(f"Состояние после добавления: {tester.state}")
    
    # 4. Пробуем ПЛОХОЙ купон (как в вашем примере)
    tester.try_apply_coupon("Test123456")
    print(f"Состояние автомата: {tester.state}")
    
    print("-" * 20)
    
    # 5. (Опционально) Пробуем ХОРОШИЙ купон
    # В Juice Shop есть купон на скидку, зашитый в кампании.
    # Попробуйте этот код (он часто работает в дефолтной версии): 'DJY-ROK-Dhu'
    # Если не сработает - ничего страшного, для отчета нам важен сам процесс проверки.
    tester.try_apply_coupon("DJY-ROK-Dhu") 
    print(f"Состояние автомата: {tester.state}")
