from ursina import *
import socket
import threading
import random
import time


# ============ СЕТЕВАЯ ЧАСТЬ ============

class Network:
    def __init__(self):
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.host = "localhost"
        self.port = 5555
        self.connected = False
        self.player_id = 0
        self.other_x = 0
        self.other_y = 0
        self.other_z = 0
        self.key_x = 0
        self.key_y = 0
        self.key_z = 0
        self.key_collected = False
        self.buffer = ""  # Буфер для частичных сообщений
        self.other_disconnected = False  # Флаг отключения другого игрока

    def create_server(self):
        try:
            server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            server.bind((self.host, self.port))
            server.listen(1)
            print("Сервер запущен")

            # Таймаут для accept, чтобы не блокировать навсегда
            server.settimeout(5)
            try:
                self.socket, addr = server.accept()
                print(f"Игрок подключился: {addr}")
                server.close()
            except socket.timeout:
                print("Таймаут ожидания подключения")
                server.close()
                return False

            self.socket.send(b"1")
            self.player_id = 1
            self.connected = True
            self.socket.setblocking(False)
            return True
        except Exception as e:
            print(f"Ошибка сервера: {e}")
            return False

    def connect(self):
        try:
            self.socket.settimeout(5)  # Таймаут подключения
            self.socket.connect((self.host, self.port))
            self.socket.settimeout(None)  # Убираем таймаут после подключения

            data = self.socket.recv(1024).decode().strip()
            self.player_id = int(data)
            self.connected = True
            self.socket.setblocking(False)
            print(f"Подключено! ID: {self.player_id}")
            return True
        except Exception as e:
            print(f"Ошибка подключения: {e}")
            return False

    def send_pos(self, x, y, z):
        if not self.connected:
            return
        try:
            self.socket.send(f"P{x:.2f},{y:.2f},{z:.2f}\n".encode())
        except:
            self.handle_disconnect()

    def send_key_pos(self, x, y, z):
        if not self.connected:
            return
        try:
            self.socket.send(f"K{x:.2f},{y:.2f},{z:.2f}\n".encode())
        except:
            self.handle_disconnect()

    def send_key_collected(self):
        if not self.connected:
            return
        try:
            self.socket.send("C\n".encode())
        except:
            self.handle_disconnect()

    def send_restart(self):
        if not self.connected:
            return
        try:
            self.socket.send("R\n".encode())
        except:
            self.handle_disconnect()

    def handle_disconnect(self):
        """Обработка отключения"""
        if self.connected:
            self.connected = False
            self.other_disconnected = True
            print("Другой игрок отключился")

    def get_data(self):
        if not self.connected:
            return []

        try:
            data = self.socket.recv(1024).decode()
            if not data:
                self.handle_disconnect()
                return []

            # Добавляем новые данные в буфер
            self.buffer += data

            # Разбиваем на сообщения по символу новой строки
            messages = self.buffer.split('\n')

            # Последний элемент может быть неполным, оставляем в буфере
            self.buffer = messages[-1]

            # Возвращаем полные сообщения (кроме последнего неполного)
            return messages[:-1]

        except socket.error:
            # Нет данных (неблокирующий режим) - нормально
            return []
        except Exception as e:
            print(f"Ошибка получения данных: {e}")
            self.handle_disconnect()
            return []

    def close(self):
        if self.socket:
            try:
                self.socket.close()
            except:
                pass


# ============ ИГРОВАЯ ЧАСТЬ ============

app = Ursina(title="BLIND ESCAPE")
window.borderless = False
window.fullscreen = False
window.size = (800, 600)


class Game:
    def __init__(self, network, is_host):
        self.network = network
        self.is_host = is_host
        self.other_player = None
        self.key = None
        self.key_collected = False
        self.game_over = False
        self.walls = []
        self.arrow = None  # Стрелка-указатель для помощника
        self.disconnect_text = None

        # Создаем комнату (20x20)
        self.create_room()

        # Создаем ПРОСТЫЕ стены лабиринта
        self.create_maze_walls()

        # Создаем игрока
        self.create_player()

        # Создаем ключ и дверь
        self.create_items()

        # Создаем интерфейс
        self.create_ui()

        # Если мы хост, отправляем позицию ключа клиенту
        if self.is_host:
            self.send_key_position()

    def create_room(self):
        # Пол (от -10 до 10)
        for x in range(-10, 11):
            for z in range(-10, 11):
                color_choice = color.gray if (x + z) % 2 == 0 else color.dark_gray
                Entity(
                    model='cube',
                    color=color_choice,
                    position=(x, -0.05, z),
                    scale=(0.95, 0.1, 0.95),
                    collider='box'  # Добавляем коллайдер для пола
                )

        # Внешние стены
        wall_color = color.rgb(101, 67, 33)

        # Задняя стена
        wall = Entity(
            model='cube',
            color=wall_color,
            scale=(21, 3, 0.5),
            position=(0, 1.5, -10.5),
            collider='box'
        )
        self.walls.append(wall)

        # Передняя стена с проходом для двери
        wall = Entity(
            model='cube',
            color=wall_color,
            scale=(8, 3, 0.5),
            position=(-6, 1.5, 10.5),
            collider='box'
        )
        self.walls.append(wall)

        wall = Entity(
            model='cube',
            color=wall_color,
            scale=(8, 3, 0.5),
            position=(6, 1.5, 10.5),
            collider='box'
        )
        self.walls.append(wall)

        # Левая стена
        wall = Entity(
            model='cube',
            color=wall_color,
            scale=(0.5, 3, 21),
            position=(-10.5, 1.5, 0),
            collider='box'
        )
        self.walls.append(wall)

        # Правая стена
        wall = Entity(
            model='cube',
            color=wall_color,
            scale=(0.5, 3, 21),
            position=(10.5, 1.5, 0),
            collider='box'
        )
        self.walls.append(wall)

        # Углы
        corners = [
            (-10.5, 1.5, -10.5),
            (10.5, 1.5, -10.5),
            (-10.5, 1.5, 10.5),
            (10.5, 1.5, 10.5)
        ]
        for pos in corners:
            wall = Entity(
                model='cube',
                color=wall_color,
                scale=(0.5, 3, 0.5),
                position=pos,
                collider='box'
            )
            self.walls.append(wall)

    def create_maze_walls(self):
        """Улучшенный лабиринт с проверкой коллизий"""
        wall_color = color.rgb(139, 69, 19)
        wall_height = 2.5

        # Стены лабиринта
        maze_walls = [
            # Горизонтальные стены
            (-5, -7, 4, 0.5),
            (5, -7, 4, 0.5),
            (-5, -3, 4, 0.5),
            (5, -3, 4, 0.5),
            (-5, 1, 4, 0.5),
            (5, 1, 4, 0.5),
            (-5, 5, 4, 0.5),
            (5, 5, 4, 0.5),

            # Вертикальные стены
            (-7, -5, 0.5, 4),
            (-7, 0, 0.5, 4),
            (-7, 5, 0.5, 4),
            (7, -5, 0.5, 4),
            (7, 0, 0.5, 4),
            (7, 5, 0.5, 4),

            # Дополнительные стены для сложности
            (-2, -5, 0.5, 4),
            (2, -5, 0.5, 4),
            (-2, 2, 0.5, 4),
            (2, 2, 0.5, 4),
        ]

        for x, z, scale_x, scale_z in maze_walls:
            # Проверяем, не накладывается ли стена на другие объекты
            wall = Entity(
                model='cube',
                color=wall_color,
                scale=(scale_x, wall_height, scale_z),
                position=(x, wall_height / 2, z),
                collider='box'
            )

            # Проверяем коллизию с уже существующими стенами
            collision = False
            for existing_wall in self.walls:
                if wall.intersects(existing_wall).hit:
                    collision = True
                    destroy(wall)
                    break

            if not collision:
                self.walls.append(wall)

    def create_player(self):
        if self.is_host:
            # Слепой игрок
            self.player = Entity(
                model='cube',
                color=color.red,
                scale=(0.8, 1.8, 0.8),
                position=(-8, 0.9, -8),
                collider='box'
            )
            camera.parent = self.player
            camera.position = (0, 1.8, 0)
            camera.rotation = (0, 0, 0)
            scene.fog_density = 0.05
            scene.fog_color = color.black
            mouse.locked = True
            mouse.visible = False
            print(f"Хост заспавнен в: {self.player.position}")
        else:
            # Помощник
            self.player = Entity(
                model='sphere',
                color=color.blue,
                scale=0.7,
                position=(8, 0.5, 8),
                collider='sphere'
            )
            camera.position = (0, 25, 0)
            camera.rotation_x = 90
            mouse.locked = False
            mouse.visible = True
            print(f"Клиент заспавнен в: {self.player.position}")

            # Создаем стрелку-указатель на слепого игрока
            self.arrow = Entity(
                model='cube',
                color=color.lime,
                scale=(0.2, 0.2, 0.2),
                position=(0, 2, 0)
            )

    def create_items(self):
        # Дверь
        self.door = Entity(
            model='cube',
            color=color.orange,
            scale=(2, 3, 0.5),
            position=(8, 1.5, 9.5),
            collider='box'
        )

        # Текст над дверью
        Text("ВЫХОД", parent=self.door, y=2, z=0.3, scale=3, color=color.white)

        if self.is_host:
            # Позиции для ключа
            key_positions = [
                (-7, 0.3, -7), (-3, 0.3, -7), (3, 0.3, -7), (7, 0.3, -7),
                (-7, 0.3, -3), (-3, 0.3, -3), (3, 0.3, -3), (7, 0.3, -3),
                (-7, 0.3, 3), (-3, 0.3, 3), (3, 0.3, 3), (7, 0.3, 3),
                (-7, 0.3, 7), (-3, 0.3, 7), (3, 0.3, 7), (7, 0.3, 7),
            ]

            # Выбираем позицию, не слишком близко к стенам
            valid_positions = []
            for pos in key_positions:
                self.player.position = pos
                collision = self.check_collision(pos)
                if not collision:
                    valid_positions.append(pos)

            if valid_positions:
                self.key_pos = random.choice(valid_positions)
            else:
                self.key_pos = random.choice(key_positions)

            self.key = Entity(
                model='cube',
                color=color.gold,
                scale=(0.6, 0.4, 0.3),
                position=self.key_pos,
                collider='box'
            )
            # Добавляем свечение
            PointLight(parent=self.key, color=color.yellow, position=(0, 1, 0))
            Text("КЛЮЧ", parent=self.key, y=0.8, scale=2, color=color.yellow)
            print(f"Ключ заспавнен в: {self.key_pos}")
        else:
            self.key = None
            self.key_pos = None

    def create_ui(self):
        role = "СЛЕПОЙ" if self.is_host else "ПОМОЩНИК"
        role_color = color.red if self.is_host else color.blue

        self.role_text = Text(f"Вы: {role}", position=(-0.8, 0.4), scale=1.5, color=role_color)

        if self.is_host:
            self.controls_text = Text("WASD - движение\nМышь - осмотр", position=(-0.8, 0.3), scale=1.2)
        else:
            self.controls_text = Text("Стрелки - движение", position=(-0.8, 0.3), scale=1.2)

        self.key_text = Text("Ключ: не найден", position=(-0.8, 0.2), scale=1.2, color=color.red)

        self.restart_text = None

    def send_key_position(self):
        """Отправка позиции ключа клиенту"""
        if self.key_pos:
            self.network.send_key_pos(
                self.key_pos[0],
                self.key_pos[1],
                self.key_pos[2]
            )

    def check_collision(self, new_position):
        """Проверка столкновения со стенами"""
        old_pos = self.player.position
        self.player.position = new_position

        collision = False
        for wall in self.walls:
            if self.player.intersects(wall).hit:
                collision = True
                break

        self.player.position = old_pos
        return collision

    def handle_disconnect(self):
        """Обработка отключения другого игрока"""
        if not self.disconnect_text:
            self.disconnect_text = Text(
                "ДРУГОЙ ИГРОК ОТКЛЮЧИЛСЯ\nНажмите ESC для выхода в меню",
                origin=(0, 0),
                scale=2,
                color=color.red
            )
        self.game_over = True

    def show_restart_button(self):
        """Показать кнопку перезапуска"""
        if not self.restart_text:
            self.restart_text = Text(
                "ПОБЕДА!\nНажмите R для перезапуска\nESC для выхода в меню",
                origin=(0, 0),
                scale=2,
                color=color.gold
            )

    def restart_game(self):
        """Перезапуск игры"""
        # Удаляем старые объекты
        if self.other_player:
            destroy(self.other_player)
        if self.key:
            destroy(self.key)
        if self.arrow:
            destroy(self.arrow)

        # Создаем заново
        self.other_player = None
        self.key_collected = False
        self.game_over = False

        # Перемещаем игроков на стартовые позиции
        if self.is_host:
            self.player.position = (-8, 0.9, -8)
            camera.parent = self.player
            camera.position = (0, 1.8, 0)
            camera.rotation = (0, 0, 0)
        else:
            self.player.position = (8, 0.5, 8)

        # Создаем новый ключ
        self.create_items()

        # Отправляем информацию о перезапуске
        if self.is_host:
            self.send_key_position()

        # Обновляем UI
        self.key_text.text = "Ключ: не найден"
        self.key_text.color = color.red
        if self.restart_text:
            destroy(self.restart_text)
            self.restart_text = None

    def update(self):
        # Проверка отключения
        if self.network.other_disconnected:
            self.handle_disconnect()

        if self.game_over:
            # Обработка клавиш в меню завершения
            if held_keys['escape']:
                # Возврат в меню
                if self.network:
                    self.network.close()
                menu.__init__()  # Перезапускаем меню
                destroy(self.player)
                if self.other_player:
                    destroy(self.other_player)
                return

            if self.restart_text and held_keys['r']:
                self.restart_game()
                if self.is_host:
                    self.network.send_restart()
            return

        # Обработка сетевых данных
        messages = self.network.get_data()
        for msg in messages:
            if not msg:
                continue

            msg_type = msg[0]
            if msg_type == 'P':  # Позиция игрока
                try:
                    pos_data = msg[1:].split(',')
                    if len(pos_data) == 3:
                        x, y, z = map(float, pos_data)

                        if not self.other_player:
                            if self.is_host:
                                self.other_player = Entity(
                                    model='sphere',
                                    color=color.blue,
                                    scale=0.7,
                                    position=(x, y, z)
                                )
                            else:
                                self.other_player = Entity(
                                    model='cube',
                                    color=color.red,
                                    scale=(0.8, 1.8, 0.8),
                                    position=(x, y, z)
                                )
                        else:
                            self.other_player.position = (x, y, z)

                            # Для помощника обновляем стрелку
                            if not self.is_host and self.other_player:
                                direction = self.other_player.position - self.player.position
                                if direction.length() > 0:
                                    direction = direction.normalized()
                                    self.arrow.position = self.player.position + direction * 2
                                    self.arrow.look_at(self.other_player.position)
                except Exception as e:
                    print(f"Ошибка обработки позиции: {e}")

            elif msg_type == 'K':  # Позиция ключа
                try:
                    pos_data = msg[1:].split(',')
                    if len(pos_data) == 3 and not self.is_host and not self.key:
                        x, y, z = map(float, pos_data)
                        self.key_pos = (x, y, z)

                        self.key = Entity(
                            model='cube',
                            color=color.gold,
                            scale=(0.6, 0.4, 0.3),
                            position=self.key_pos,
                            collider='box'
                        )
                        PointLight(parent=self.key, color=color.yellow, position=(0, 1, 0))
                        Text("КЛЮЧ", parent=self.key, y=0.8, scale=2, color=color.yellow)
                        print(f"Клиент получил позицию ключа: {self.key_pos}")
                except Exception as e:
                    print(f"Ошибка обработки ключа: {e}")

            elif msg_type == 'C':  # Ключ собран
                self.key_collected = True
                if self.key:
                    destroy(self.key)
                    self.key = None
                self.key_text.text = "Ключ: НАЙДЕН!"
                self.key_text.color = color.green
                print("Ключ собран другим игроком")

            elif msg_type == 'R':  # Перезапуск
                self.restart_game()

        # Движение игрока
        self.move_player()

        # Отправка своей позиции
        if not self.game_over:
            self.network.send_pos(self.player.x, self.player.y, self.player.z)

        # Проверка сбора ключа (только хост)
        if self.is_host and self.key and not self.key_collected:
            dist = distance(self.player.position, self.key.position)
            if dist < 3:
                self.key_collected = True
                destroy(self.key)
                self.key = None
                self.key_text.text = "Ключ: НАЙДЕН!"
                self.key_text.color = color.green

                # Сообщаем клиенту, что ключ собран
                self.network.send_key_collected()
                print("Ключ собран!")

        # Проверка выхода
        if self.is_host and self.key_collected:
            dist = distance(self.player.position, self.door.position)
            if dist < 4:
                self.game_over = True
                self.show_restart_button()
                print("Победа!")

    def move_player(self):
        speed = 8 * time.dt
        new_position = Vec3(self.player.position)

        if self.is_host:
            # Движение слепого
            move = Vec3(0, 0, 0)
            if held_keys['w']: move += camera.forward
            if held_keys['s']: move -= camera.forward
            if held_keys['a']: move -= camera.right
            if held_keys['d']: move += camera.right
            move.y = 0

            if move.length() > 0:
                move = move.normalized() * speed
                new_position = self.player.position + move

                # Проверяем коллизию перед движением
                if not self.check_collision(new_position):
                    self.player.position = new_position

            # Поворот камеры
            camera.rotation_y += mouse.velocity[0] * 40
            camera.rotation_x -= mouse.velocity[1] * 40
            camera.rotation_x = clamp(camera.rotation_x, -30, 30)

        else:
            # Движение помощника
            if held_keys['up arrow']:
                new_position.z += speed
            if held_keys['down arrow']:
                new_position.z -= speed
            if held_keys['left arrow']:
                new_position.x -= speed
            if held_keys['right arrow']:
                new_position.x += speed

            # Проверяем коллизию перед движением
            if not self.check_collision(new_position):
                self.player.position = new_position

            camera.position = self.player.position + (0, 25, 0)


def distance(a, b):
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2) ** 0.5


# ============ МЕНЮ ============

class Menu:
    def __init__(self):
        self.network = None
        self.game = None
        self.menu_entities = []
        self.create_menu()

    def create_menu(self):
        # Очищаем предыдущие сущности
        for e in self.menu_entities:
            destroy(e)
        self.menu_entities.clear()

        self.menu_entities.append(Text("BLIND ESCAPE", origin=(0, 0), scale=3, y=0.3))

        host_btn = Button(
            text="HOST (Слепой)",
            color=color.red,
            scale=(0.4, 0.1),
            y=0.1,
            on_click=self.host_game
        )
        self.menu_entities.append(host_btn)

        connect_btn = Button(
            text="CONNECT (Помощник)",
            color=color.blue,
            scale=(0.4, 0.1),
            y=-0.05,
            on_click=self.connect_game
        )
        self.menu_entities.append(connect_btn)

        self.ip_input = InputField(
            default_value="localhost",
            scale=(0.4, 0.05),
            y=-0.2
        )
        self.menu_entities.append(self.ip_input)

        self.status = Text("", y=-0.35)
        self.menu_entities.append(self.status)

        quit_btn = Button(
            text="ВЫХОД",
            color=color.gray,
            scale=(0.2, 0.07),
            y=-0.45,
            on_click=self.quit_game
        )
        self.menu_entities.append(quit_btn)

    def host_game(self):
        self.status.text = "Создание сервера... Ожидание игрока..."
        self.network = Network()

        def create():
            if self.network.create_server():
                self.status.text = "Сервер создан! Игрок подключился!"
                self.start_game(True)
            else:
                self.status.text = "Ошибка создания сервера или таймаут!"

        threading.Thread(target=create, daemon=True).start()

    def connect_game(self):
        self.status.text = "Подключение..."
        self.network = Network()
        self.network.host = self.ip_input.text

        def connect():
            if self.network.connect():
                self.status.text = "Подключено!"
                self.start_game(False)
            else:
                self.status.text = "Ошибка подключения!"

        threading.Thread(target=connect, daemon=True).start()

    def start_game(self, is_host):
        # Очищаем меню
        for e in self.menu_entities:
            destroy(e)
        self.menu_entities.clear()

        # Запускаем игру
        self.game = Game(self.network, is_host)

    def quit_game(self):
        if self.network:
            self.network.close()
        application.quit()


# ============ ЗАПУСК ============

def update():
    if menu.game:
        menu.game.update()


menu = Menu()
app.run()