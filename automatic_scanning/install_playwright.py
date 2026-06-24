"""
强制安装 Playwright 浏览器
"""
import subprocess
import sys

def install_browser():
    print("=== 尝试安装 Playwright 浏览器 ===\n")
    
    # 方法1: 使用 subprocess 调用
    print("方法1: 使用 subprocess 调用...")
    try:
        result = subprocess.run(
            [sys.executable, "-m", "playwright", "install", "chromium"],
            capture_output=True,
            text=True,
            timeout=300
        )
        print(f"退出码: {result.returncode}")
        print(f"标准输出:\n{result.stdout}")
        print(f"错误输出:\n{result.stderr}")
    except subprocess.TimeoutExpired:
        print("超时，可能正在下载...")
    except Exception as e:
        print(f"错误: {e}")
    
    print("\n---")
    
    # 方法2: 直接调用 playwright 模块的安装函数
    print("\n方法2: 直接调用 playwright 模块...")
    try:
        from playwright.__main__ import main
        main(["install", "chromium"])
    except Exception as e:
        print(f"错误: {e}")
    
    print("\n---")
    
    # 检查是否安装成功
    print("\n检查安装结果...")
    import os
    browser_path = r"C:\Users\Administrator\AppData\Local\Programs\Python\Python310\lib\site-packages\playwright\driver\package\.local-browsers"
    if os.path.exists(browser_path):
        dirs = os.listdir(browser_path)
        if dirs:
            print(f"找到浏览器目录: {dirs}")
            print("✅ 安装成功！")
        else:
            print("浏览器目录为空")
    else:
        print("浏览器目录不存在")

if __name__ == "__main__":
    install_browser()