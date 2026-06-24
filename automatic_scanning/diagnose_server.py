"""
服务器环境诊断工具 - 排查 500 错误
"""
import sys
import os
import traceback

def diagnose():
    print("=== 服务器环境诊断 ===\n")
    
    issues = []
    
    # 1. 检查操作系统
    print("1. 操作系统:")
    print(f"   {sys.platform}")
    if sys.platform != "win32":
        issues.append("服务器不是 Windows 系统，win32 模块无法使用")
    print()
    
    # 2. 检查 pywin32
    print("2. 检查 pywin32 模块:")
    win32_modules = ["win32con", "win32print", "win32ui"]
    for mod in win32_modules:
        try:
            __import__(mod)
            print(f"   ✓ {mod}")
        except ImportError as e:
            print(f"   ✗ {mod} - {e}")
            issues.append(f"缺少 {mod}，请安装 pywin32")
    print()
    
    # 3. 检查 webskt 导入
    print("3. 检查 webskt 模块导入:")
    try:
        from webskt import WebSkt
        print("   ✓ webskt 模块导入成功")
    except Exception as e:
        print(f"   ✗ webskt 导入失败: {e}")
        traceback.print_exc()
        issues.append(f"webskt 导入失败: {e}")
    print()
    
    # 4. 检查 HTML 模板
    print("4. 检查 HTML 模板文件:")
    html_file = "imgpdf.html"
    if os.path.exists(html_file):
        print(f"   ✓ 找到模板: {os.path.abspath(html_file)}")
    else:
        print(f"   ✗ 未找到模板: {os.path.abspath(html_file)}")
        issues.append("缺少 imgpdf.html 模板文件")
    print()
    
    # 5. 检查 Playwright
    print("5. 检查 Playwright:")
    try:
        from playwright.sync_api import sync_playwright
        print("   ✓ playwright 模块可用")
        
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                browser.close()
                print("   ✓ Chromium 浏览器可用")
        except Exception as e:
            print(f"   ✗ Chromium 启动失败: {e}")
            issues.append("Playwright 浏览器未安装，请运行: playwright install chromium")
    except Exception as e:
        print(f"   ✗ playwright 模块错误: {e}")
        issues.append(f"playwright 模块错误: {e}")
    print()
    
    # 6. 检查 Python 路径
    print("6. Python 路径:")
    print(f"   {sys.executable}")
    print(f"   {sys.path[:3]}")
    print()
    
    # 总结
    print("=== 诊断结果 ===")
    if issues:
        print(f"\n发现 {len(issues)} 个问题:")
        for i, issue in enumerate(issues, 1):
            print(f"  {i}. {issue}")
        print("\n请按以下步骤修复:")
        print("  1. 如果缺少 pywin32: pip install pywin32")
        print("  2. 如果缺少浏览器: playwright install chromium")
        print("  3. 如果缺少模板: 确保 imgpdf.html 在当前目录")
        return False
    else:
        print("\n✅ 所有检查通过！")
        return True

if __name__ == "__main__":
    success = diagnose()
    sys.exit(0 if success else 1)