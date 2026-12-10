import os
import sys

print("=== 测试基本功能 ===")

try:
    import pandas as pd
    print("1. pandas 导入成功")
except Exception as e:
    print(f"1. pandas 导入失败: {e}")

try:
    from bs4 import BeautifulSoup
    print("2. BeautifulSoup 导入成功")
except Exception as e:
    print(f"2. BeautifulSoup 导入失败: {e}")

try:
    from selenium import webdriver
    print("3. selenium 导入成功")
except Exception as e:
    print(f"3. selenium 导入失败: {e}")

try:
    from selenium.webdriver.chrome.options import Options
    print("4. selenium Options 导入成功")
except Exception as e:
    print(f"4. selenium Options 导入失败: {e}")

print("\n=== 测试浏览器 ===")
try:
    options = Options()
    options.add_argument('--headless=new')
    options.add_argument('--disable-gpu')
    options.add_argument('--no-sandbox')
    
    try:
        from selenium.webdriver.chrome.service import Service
        from webdriver_manager.chrome import ChromeDriverManager
        driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)
        print("5. Chrome浏览器启动成功 (使用 webdriver_manager)")
    except Exception as e1:
        print(f"5. 尝试 webdriver_manager 失败: {e1}")
        driver = webdriver.Chrome(options=options)
        print("5. Chrome浏览器启动成功 (使用系统Chrome)")
    
    driver.set_page_load_timeout(30)
    print("6. 页面加载超时设置成功")
    
    driver.quit()
    print("7. 浏览器关闭成功")
    
except Exception as e:
    print(f"浏览器测试失败: {e}")

print("\n=== 测试完成 ===")
