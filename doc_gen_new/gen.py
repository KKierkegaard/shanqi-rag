#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import sys
import subprocess

def clear_screen():
    """清屏函数"""
    os.system('cls' if os.name == 'nt' else 'clear')

def run_script(folder_name, script_name):
    """切换到对应目录并运行脚本"""
    try:
        # 获取脚本的完整路径
        script_dir = os.path.join(os.getcwd(), folder_name)
        script_path = os.path.join(script_dir, script_name)
        
        print(f"\n切换到目录: {script_dir}")
        print(f"正在运行: {script_path}")
        print("-" * 50)
        
        # 保存当前工作目录
        original_dir = os.getcwd()
        
        # 切换到目标目录
        os.chdir(script_dir)
        
        # 在目标目录下运行脚本
        result = subprocess.run([sys.executable, script_name], 
                              capture_output=False, 
                              text=True)
        
        # 切回原目录
        os.chdir(original_dir)
        
        if result.returncode != 0:
            print(f"\n脚本运行出错，返回码: {result.returncode}")
            
    except FileNotFoundError:
        print(f"\n错误: 找不到文件夹 {folder_name} 或文件 {script_name}")
    except Exception as e:
        print(f"\n运行出错: {e}")
    
    print("-" * 50)
    input("\n按回车键继续...")

def main():
    """主程序"""
    
    # 定义文件夹名称和对应的脚本文件
    scripts = {
        'a1': ('a1', 'a1.py'),
        'a2-1': ('a2-1', 'a2-1.py'),
        'a2-2': ('a2-2', 'a2-2.py'),
        'a2-3': ('a2-3', 'a2-3.py'),
        'a4': ('a4', 'a4.py'),
        'e2': ('e2', 'e2.py')
    }
    
    # 退出命令
    exit_commands = ['exit', 'quit', 'q', '退出']
    
    while True:
        clear_screen()
        print("=" * 50)
        print("          文档一键生成器")
        print("=" * 50)
        print("\n可用的文档名称:")
        for key in scripts.keys():
            print(f"  - {key}")
        print("\n退出命令: exit / quit / q / 退出")
        print("-" * 50)
        
        # 获取用户输入
        user_input = input("请输入文档名称: ").strip().lower()
        
        # 检查是否退出
        if user_input in exit_commands:
            print("\n程序退出，再见！")
            break
        
        # 检查输入是否有效
        if user_input in scripts:
            folder, script = scripts[user_input]
            run_script(folder, script)
        else:
            print(f"\n错误: '{user_input}' 不是有效的文档名称")
            input("\n按回车键继续...")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n程序被用户中断")
        sys.exit(0)