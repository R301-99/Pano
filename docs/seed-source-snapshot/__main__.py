#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CLI 贪吃蛇游戏 - 纯标准库实现
支持方向键控制（POSIX 兼容），碰撞检测，得分计数与游戏结束提示
"""

import sys
import time
import random
import os
import threading
import signal

# 尝试导入 termios 和 tty 用于 Unix/macOS 方向键支持
try:
    import termios
    import tty
    HAS_TERMIO = True
except ImportError:
    HAS_TERMIO = False

# Windows 检测（虽然 Pano 运行环境默认为 Linux/macOS，但为了完整性）
IS_WINDOWS = sys.platform == "win32"
if IS_WINDOWS:
    try:
        import msvcrt
        HAS_MSVCRT = True
    except ImportError:
        HAS_MSVCRT = False
else:
    HAS_MSVCRT = False

class SnakeGame:
    def __init__(self, width=60, height=20):
        self.width = width
        self.height = height
        self.reset()
        
    def reset(self):
        # 初始化蛇：从中间开始，长度为 3
        self.snake = [(self.height // 2, self.width // 2),
                      (self.height // 2, self.width // 2 - 1),
                      (self.height // 2, self.width // 2 - 2)]
        self.direction = 'RIGHT'  # 初始方向向右
        self.food = self._generate_food()
        self.score = 0
        self.game_over = False
        self.paused = False
        
    def _generate_food(self):
        """生成食物，确保不在蛇身上"""
        while True:
            food_y = random.randint(1, self.height - 2)
            food_x = random.randint(1, self.width - 2)
            if (food_y, food_x) not in self.snake:
                return (food_y, food_x)
    
    def _get_key(self):
        """获取用户输入的按键"""
        if HAS_TERMIO:
            # Unix/macOS 方式：使用 termios
            try:
                # 保存当前终端设置
                old_settings = termios.tcgetattr(sys.stdin)
                try:
                    tty.setraw(sys.stdin.fileno())
                    ch = sys.stdin.read(1)
                    
                    # 处理方向键（ESC序列：\x1b[A, \x1b[B, \x1b[C, \x1b[D）
                    if ch == '\x1b':
                        # 读取后续两个字符
                        ch2 = sys.stdin.read(1)
                        ch3 = sys.stdin.read(1)
                        if ch2 == '[':
                            if ch3 == 'A':
                                return 'UP'
                            elif ch3 == 'B':
                                return 'DOWN'
                            elif ch3 == 'C':
                                return 'RIGHT'
                            elif ch3 == 'D':
                                return 'LEFT'
                    return ch
                finally:
                    termios.tcsetattr(sys.stdin, termios.TCSADRAIN, old_settings)
            except:
                pass
        
        # 降级方案：使用简单的字符输入（w/a/s/d 或 WASD）
        try:
            # 尝试非阻塞读取
            if HAS_MSVCRT and IS_WINDOWS:
                if msvcrt.kbhit():
                    ch = msvcrt.getch().decode('utf-8').lower()
                    return self._map_char_to_direction(ch)
            else:
                # Unix 非阻塞方式（简单版本）
                import select
                if select.select([sys.stdin], [], [], 0)[0]:
                    ch = sys.stdin.read(1).strip().lower()
                    return self._map_char_to_direction(ch)
        except:
            pass
            
        # 最终降级：阻塞读取单个字符
        try:
            ch = input().strip().lower()
            return self._map_char_to_direction(ch)
        except:
            return None
    
    def _map_char_to_direction(self, ch):
        """将字符映射到方向"""
        if ch in ['w', 'k', '^']:
            return 'UP'
        elif ch in ['s', 'j', 'v']:
            return 'DOWN'
        elif ch in ['d', 'l', '>']:
            return 'RIGHT'
        elif ch in ['a', 'h', '<']:
            return 'LEFT'
        elif ch in ['q', 'x']:
            return 'QUIT'
        elif ch in ['p', ' '] :
            return 'PAUSE'
        return None
    
    def _move_snake(self):
        """移动蛇"""
        if self.game_over or self.paused:
            return
            
        head_y, head_x = self.snake[0]
        
        # 根据方向计算新头部位置
        if self.direction == 'UP':
            new_head = (head_y - 1, head_x)
        elif self.direction == 'DOWN':
            new_head = (head_y + 1, head_x)
        elif self.direction == 'LEFT':
            new_head = (head_y, head_x - 1)
        elif self.direction == 'RIGHT':
            new_head = (head_y, head_x + 1)
        else:
            return
            
        # 检查碰撞边界
        if (new_head[0] <= 0 or new_head[0] >= self.height - 1 or
            new_head[1] <= 0 or new_head[1] >= self.width - 1):
            self.game_over = True
            return
            
        # 检查碰撞自身
        if new_head in self.snake:
            self.game_over = True
            return
            
        # 移动蛇：在头部插入新位置，移除尾部
        self.snake.insert(0, new_head)
        
        # 如果吃到食物
        if new_head == self.food:
            self.score += 1
            self.food = self._generate_food()
        else:
            self.snake.pop()  # 移除尾部
    
    def _draw(self):
        """绘制游戏画面"""
        # 清屏
        os.system('clear' if os.name != 'nt' else 'cls')
        
        # 创建游戏区域
        board = []
        for y in range(self.height):
            if y == 0 or y == self.height - 1:
                # 边界顶部和底部
                board.append('+' + '-' * (self.width - 2) + '+')
            else:
                # 中间行
                row = []
                for x in range(self.width):
                    if x == 0 or x == self.width - 1:
                        row.append('|')
                    elif (y, x) == self.food:
                        row.append('●')  # 食物
                    elif (y, x) in self.snake:
                        if (y, x) == self.snake[0]:
                            row.append('★')  # 蛇头
                        else:
                            row.append('█')  # 蛇身
                    else:
                        row.append(' ')  # 空格
                board.append(''.join(row))
        
        # 绘制游戏信息
        print("\n" + "=" * self.width)
        print(f"贪吃蛇游戏 | 得分: {self.score} | 方向键控制 | Q退出 | P暂停")
        print("=" * self.width)
        
        # 打印游戏板
        for line in board:
            print(line)
        
        # 游戏结束提示
        if self.game_over:
            print("\n" + "!" * self.width)
            print(f"          GAME OVER! Final Score: {self.score}")
            print("!" * self.width)
            print("\n按任意键退出...")
        
        if self.paused:
            print("\n" + "-" * self.width)
            print("                          PAUSED")
            print("-" * self.width)
    
    def _handle_input(self):
        """处理用户输入"""
        key = self._get_key()
        
        if key == 'UP' and self.direction != 'DOWN':
            self.direction = 'UP'
        elif key == 'DOWN' and self.direction != 'UP':
            self.direction = 'DOWN'
        elif key == 'LEFT' and self.direction != 'RIGHT':
            self.direction = 'LEFT'
        elif key == 'RIGHT' and self.direction != 'LEFT':
            self.direction = 'RIGHT'
        elif key == 'QUIT':
            self.game_over = True
        elif key == 'PAUSE':
            self.paused = not self.paused
    
    def run(self):
        """运行游戏主循环"""
        # 设置信号处理器以便优雅退出
        def signal_handler(sig, frame):
            self.game_over = True
        
        signal.signal(signal.SIGINT, signal_handler)
        
        # 游戏主循环
        last_move_time = time.time()
        move_interval = 0.15  # 初始速度：每0.15秒移动一次
        
        try:
            while not self.game_over:
                # 处理输入
                self._handle_input()
                
                # 移动蛇（基于时间间隔）
                current_time = time.time()
                if current_time - last_move_time > move_interval and not self.paused:
                    self._move_snake()
                    last_move_time = current_time
                    
                    # 随着分数增加，逐渐加快速度（最高到0.05秒）
                    if self.score > 0:
                        move_interval = max(0.05, 0.15 - (self.score * 0.005))
                
                # 绘制画面
                self._draw()
                
                # 短暂休眠以控制帧率
                time.sleep(0.05)
                
        except KeyboardInterrupt:
            self.game_over = True
        except Exception as e:
            # 发生错误时安全退出
            pass
        
        # 最终绘制
        self._draw()
        
        # 等待用户按键退出
        if self.game_over:
            try:
                # 尝试读取一个字符
                if HAS_TERMIO:
                    old_settings = termios.tcgetattr(sys.stdin)
                    try:
                        tty.setraw(sys.stdin.fileno())
                        sys.stdin.read(1)
                    finally:
                        termios.tcsetattr(sys.stdin, termios.TCSADRAIN, old_settings)
                else:
                    input("按回车键退出...")
            except:
                pass


def main():
    """主函数"""
    print("欢迎来到 CLI 贪吃蛇游戏！")
    print("控制方式：")
    print("  - 方向键（↑ ↓ ← →）或 WASD 键")
    print("  - Q 或 X 退出游戏")
    print("  - P 或 空格键 暂停/继续")
    print("\n按任意键开始游戏...")
    
    try:
        # 等待用户按键
        if HAS_TERMIO:
            old_settings = termios.tcgetattr(sys.stdin)
            try:
                tty.setraw(sys.stdin.fileno())
                sys.stdin.read(1)
            finally:
                termios.tcsetattr(sys.stdin, termios.TCSADRAIN, old_settings)
        else:
            input()
    except:
        pass
    
    # 创建并运行游戏
    game = SnakeGame(width=60, height=20)
    game.run()


if __name__ == "__main__":
    main()
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CLI 贪吃蛇游戏 - 纯标准库实现
支持方向键控制（POSIX 兼容），碰撞检测，得分计数与游戏结束提示
"""

import sys
import time
import random
import os
import threading
import signal

# 尝试导入 termios 和 tty 用于 Unix/macOS 方向键支持
try:
    import termios
    import tty
    HAS_TERMIO = True
except ImportError:
    HAS_TERMIO = False

# Windows 检测（虽然 Pano 运行环境默认为 Linux/macOS，但为了完整性）
IS_WINDOWS = sys.platform == "win32"
if IS_WINDOWS:
    try:
        import msvcrt
        HAS_MSVCRT = True
    except ImportError:
        HAS_MSVCRT = False
else:
    HAS_MSVCRT = False

class SnakeGame:
    def __init__(self, width=60, height=20):
        self.width = width
        self.height = height
        self.reset()
        
    def reset(self):
        # 初始化蛇：从中间开始，长度为 3
        self.snake = [(self.height // 2, self.width // 2),
                      (self.height // 2, self.width // 2 - 1),
                      (self.height // 2, self.width // 2 - 2)]
        self.direction = 'RIGHT'  # 初始方向向右
        self.food = self._generate_food()
        self.score = 0
        self.game_over = False
        self.paused = False
        
    def _generate_food(self):
        """生成食物，确保不在蛇身上"""
        while True:
            food_y = random.randint(1, self.height - 2)
            food_x = random.randint(1, self.width - 2)
            if (food_y, food_x) not in self.snake:
                return (food_y, food_x)
    
    def _get_key(self):
        """获取用户输入的按键"""
        if HAS_TERMIO:
            # Unix/macOS 方式：使用 termios
            try:
                # 保存当前终端设置
                old_settings = termios.tcgetattr(sys.stdin)
                try:
                    tty.setraw(sys.stdin.fileno())
                    ch = sys.stdin.read(1)
                    
                    # 处理方向键（ESC序列：\x1b[A, \x1b[B, \x1b[C, \x1b[D）
                    if ch == '\x1b':
                        # 读取后续两个字符
                        ch2 = sys.stdin.read(1)
                        ch3 = sys.stdin.read(1)
                        if ch2 == '[':
                            if ch3 == 'A':
                                return 'UP'
                            elif ch3 == 'B':
                                return 'DOWN'
                            elif ch3 == 'C':
                                return 'RIGHT'
                            elif ch3 == 'D':
                                return 'LEFT'
                    return ch
                finally:
                    termios.tcsetattr(sys.stdin, termios.TCSADRAIN, old_settings)
            except:
                pass
        
        # 降级方案：使用简单的字符输入（w/a/s/d 或 WASD）
        try:
            # 尝试非阻塞读取
            if HAS_MSVCRT and IS_WINDOWS:
                if msvcrt.kbhit():
                    ch = msvcrt.getch().decode('utf-8').lower()
                    return self._map_char_to_direction(ch)
            else:
                # Unix 非阻塞方式（简单版本）
                import select
                if select.select([sys.stdin], [], [], 0)[0]:
                    ch = sys.stdin.read(1).strip().lower()
                    return self._map_char_to_direction(ch)
        except:
            pass
            
        # 最终降级：阻塞读取单个字符
        try:
            ch = input().strip().lower()
            return self._map_char_to_direction(ch)
        except:
            return None
    
    def _map_char_to_direction(self, ch):
        """将字符映射到方向"""
        if ch in ['w', 'k', '^']:
            return 'UP'
        elif ch in ['s', 'j', 'v']:
            return 'DOWN'
        elif ch in ['d', 'l', '>']:
            return 'RIGHT'
        elif ch in ['a', 'h', '<']:
            return 'LEFT'
        elif ch in ['q', 'x']:
            return 'QUIT'
        elif ch in ['p', ' '] :
            return 'PAUSE'
        return None
    
    def _move_snake(self):
        """移动蛇"""
        if self.game_over or self.paused:
            return
            
        head_y, head_x = self.snake[0]
        
        # 根据方向计算新头部位置
        if self.direction == 'UP':
            new_head = (head_y - 1, head_x)
        elif self.direction == 'DOWN':
            new_head = (head_y + 1, head_x)
        elif self.direction == 'LEFT':
            new_head = (head_y, head_x - 1)
        elif self.direction == 'RIGHT':
            new_head = (head_y, head_x + 1)
        else:
            return
            
        # 检查碰撞边界
        if (new_head[0] <= 0 or new_head[0] >= self.height - 1 or
            new_head[1] <= 0 or new_head[1] >= self.width - 1):
            self.game_over = True
            return
            
        # 检查碰撞自身
        if new_head in self.snake:
            self.game_over = True
            return
            
        # 移动蛇：在头部插入新位置，移除尾部
        self.snake.insert(0, new_head)
        
        # 如果吃到食物
        if new_head == self.food:
            self.score += 1
            self.food = self._generate_food()
        else:
            self.snake.pop()  # 移除尾部
    
    def _draw(self):
        """绘制游戏画面"""
        # 清屏
        os.system('clear' if os.name != 'nt' else 'cls')
        
        # 创建游戏区域
        board = []
        for y in range(self.height):
            if y == 0 or y == self.height - 1:
                # 边界顶部和底部
                board.append('+' + '-' * (self.width - 2) + '+')
            else:
                # 中间行
                row = []
                for x in range(self.width):
                    if x == 0 or x == self.width - 1:
                        row.append('|')
                    elif (y, x) == self.food:
                        row.append('●')  # 食物
                    elif (y, x) in self.snake:
                        if (y, x) == self.snake[0]:
                            row.append('★')  # 蛇头
                        else:
                            row.append('█')  # 蛇身
                    else:
                        row.append(' ')  # 空格
                board.append(''.join(row))
        
        # 绘制游戏信息
        print("\n" + "=" * self.width)
        print(f"贪吃蛇游戏 | 得分: {self.score} | 方向键控制 | Q退出 | P暂停")
        print("=" * self.width)
        
        # 打印游戏板
        for line in board:
            print(line)
        
        # 游戏结束提示
        if self.game_over:
            print("\n" + "!" * self.width)
            print(f"          GAME OVER! Final Score: {self.score}")
            print("!" * self.width)
            print("\n按任意键退出...")
        
        if self.paused:
            print("\n" + "-" * self.width)
            print("                          PAUSED")
            print("-" * self.width)
    
    def _handle_input(self):
        """处理用户输入"""
        key = self._get_key()
        
        if key == 'UP' and self.direction != 'DOWN':
            self.direction = 'UP'
        elif key == 'DOWN' and self.direction != 'UP':
            self.direction = 'DOWN'
        elif key == 'LEFT' and self.direction != 'RIGHT':
            self.direction = 'LEFT'
        elif key == 'RIGHT' and self.direction != 'LEFT':
            self.direction = 'RIGHT'
        elif key == 'QUIT':
            self.game_over = True
        elif key == 'PAUSE':
            self.paused = not self.paused
    
    def run(self):
        """运行游戏主循环"""
        # 设置信号处理器以便优雅退出
        def signal_handler(sig, frame):
            self.game_over = True
        
        signal.signal(signal.SIGINT, signal_handler)
        
        # 游戏主循环
        last_move_time = time.time()
        move_interval = 0.15  # 初始速度：每0.15秒移动一次
        
        try:
            while not self.game_over:
                # 处理输入
                self._handle_input()
                
                # 移动蛇（基于时间间隔）
                current_time = time.time()
                if current_time - last_move_time > move_interval and not self.paused:
                    self._move_snake()
                    last_move_time = current_time
                    
                    # 随着分数增加，逐渐加快速度（最高到0.05秒）
                    if self.score > 0:
                        move_interval = max(0.05, 0.15 - (self.score * 0.005))
                
                # 绘制画面
                self._draw()
                
                # 短暂休眠以控制帧率
                time.sleep(0.05)
                
        except KeyboardInterrupt:
            self.game_over = True
        except Exception as e:
            # 发生错误时安全退出
            pass
        
        # 最终绘制
        self._draw()
        
        # 等待用户按键退出
        if self.game_over:
            try:
                # 尝试读取一个字符
                if HAS_TERMIO:
                    old_settings = termios.tcgetattr(sys.stdin)
                    try:
                        tty.setraw(sys.stdin.fileno())
                        sys.stdin.read(1)
                    finally:
                        termios.tcsetattr(sys.stdin, termios.TCSADRAIN, old_settings)
                else:
                    input("按回车键退出...")
            except:
                pass


def main():
    """主函数"""
    print("欢迎来到 CLI 贪吃蛇游戏！")
    print("控制方式：")
    print("  - 方向键（↑ ↓ ← →）或 WASD 键")
    print("  - Q 或 X 退出游戏")
    print("  - P 或 空格键 暂停/继续")
    print("\n按任意键开始游戏...")
    
    try:
        # 等待用户按键
        if HAS_TERMIO:
            old_settings = termios.tcgetattr(sys.stdin)
            try:
                tty.setraw(sys.stdin.fileno())
                sys.stdin.read(1)
            finally:
                termios.tcsetattr(sys.stdin, termios.TCSADRAIN, old_settings)
        else:
            input()
    except:
        pass
    
    # 创建并运行游戏
    game = SnakeGame(width=60, height=20)
    game.run()


if __name__ == "__main__":
    main()
