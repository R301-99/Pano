#!/usr/bin/env python3
import sys
sys.path.insert(0, '/testbed')

from tool_impl.edit_file import edit_file
import tempfile
import os

print("="*60)
print("测试 1: 多处精确匹配")
print("="*60)

# Test 1: Multiple exact matches
with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
    f.write('''def hello():
    print('hello')

def hello():
    print('world')

def hello():
    print('goodbye')
''')
    temp_path = f.name

result = edit_file(
    path=temp_path,
    search='def hello():',
    replace='def goodbye():',
    context_window_size=10
)
print(result.error)
os.unlink(temp_path)
print()

print("="*60)
print("测试 2: 缩进容差匹配")
print("="*60)

# Test 2: Indent tolerance multiple matches
with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as f:
    f.write('''class MyClass:
        def method(self):
            pass
        
    class MyClass:
        def method(self):
            pass
''')
    temp_path = f.name

result = edit_file(
    path=temp_path,
    search='def method(self):',
    replace='def other_method(self):',
    context_window_size=10
)
print(result.error)
os.unlink(temp_path)
print()

print("="*60)
print("测试 3: 相似片段匹配 (Top-3)")
print("="*60)

# Test 3: Similar code snippets
with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
    f.write('''def calculate_sum(numbers):
    total = 0
    for n in numbers:
        total += n
    return total

def calculate_product(numbers):
    result = 1
    for n in numbers:
        result *= n
    return result

def calculate_average(numbers):
    if not numbers:
        return 0
    sum_val = 0
    for n in numbers:
        sum_val += n
    return sum_val / len(numbers)
''')
    temp_path = f.name

result = edit_file(
    path=temp_path,
    search='def calc_sum(nums):\n    total = 0\n    for n in nums:\n        total += n\n    return total',
    replace='def compute_total(nums):\n    total = 0\n    for n in nums:\n        total += n\n    return total',
    context_window_size=10
)
print(result.error)
os.unlink(temp_path)
