"""
检查依赖和环境
"""
import sys
import os

def check_dependencies():
    print("=== 检查依赖和环境 ===\n")
    
    issues = []
    
    # 1. 检查 Python 版本
    print("1. Python 版本:")
    print(f"   {sys.version}")
    if sys.version_info < (3, 8):
        issues.append("Python 版本过低，需要 3.8+")
    print()
    
    # 2. 检查关键依赖
    print("2. 检查关键依赖:")
    dependencies = [
        "flask",
        "playwright",
        "PIL",  # Pillow
        "barcode",  # python-barcode
        "win32print",  # pywin32
        "win32ui",  # pywin32
        "win32con",  # pywin32
    ]
    
    for dep in dependencies:
        try:
            __import__(dep)
            print(f"   ✓ {dep}")
        except ImportError as e:
            print(f"   ✗ {dep} - {e}")
            issues.append(f"缺少依赖: {dep}")
    print()
    
    # 3. 检查 Playwright 浏览器
    print("3. 检查 Playwright 浏览器:")
    try:
        from playwright.sync_api import sync_playwright
        print("   ✓ playwright 模块可用")
        
        # 尝试启动浏览器
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                browser.close()
                print("   ✓ Chromium 浏览器可用")
        except Exception as e:
            print(f"   ✗ Chromium 浏览器启动失败: {e}")
            issues.append(f"Playwright 浏览器未安装或启动失败，请运行: playwright install chromium")
    except Exception as e:
        print(f"   ✗ playwright 模块错误: {e}")
        issues.append(f"playwright 模块错误: {e}")
    print()
    
    # 4. 检查 HTML 模板文件
    print("4. 检查 HTML 模板文件:")
    html_paths = [
        "imgpdf.html",
        "../imgpdf.html",
        "./imgpdf.html",
    ]
    
    html_found = False
    for path in html_paths:
        full_path = os.path.abspath(path)
        if os.path.exists(full_path):
            print(f"   ✓ 找到模板: {full_path}")
            html_found = True
            break
    
    if not html_found:
        print("   ✗ 未找到 imgpdf.html 模板文件")
        issues.append("缺少 HTML 模板文件: imgpdf.html")
    print()
    
    # 5. 检查 WebSkt 类
    print("5. 检查 WebSkt 类:")
    try:
        from webskt import WebSkt
        print("   ✓ WebSkt 类可用")
        
        # 尝试创建实例
        try:
            webskt = WebSkt()
            print("   ✓ WebSkt 实例创建成功")
        except Exception as e:
            print(f"   ✗ WebSkt 实例创建失败: {e}")
            issues.append(f"WebSkt 实例创建失败: {e}")
    except Exception as e:
        print(f"   ✗ WebSkt 类导入失败: {e}")
        issues.append(f"WebSkt 类导入失败: {e}")
    print()
    
    # 6. 检查环境变量
    print("6. 检查环境变量:")
    playwright_path = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if playwright_path:
        print(f"   PLAYWRIGHT_BROWSERS_PATH = {playwright_path}")
    else:
        print("   PLAYWRIGHT_BROWSERS_PATH 未设置")
    print()
    
    # 总结
    print("=== 检查结果 ===")
    if issues:
        print(f"\n发现 {len(issues)} 个问题:")
        for i, issue in enumerate(issues, 1):
            print(f"{i}. {issue}")
        print("\n请解决以上问题后重试。")
        return False
    else:
        print("\n✅ 所有检查通过！")
        return True

if __name__ == "__main__":
    success = check_dependencies()
    sys.exit(0 if success else 1)