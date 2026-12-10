import requests
import time
import os
import argparse
import json
import csv
import re
import logging
import concurrent.futures
import threading
import sqlite3
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime, timedelta
from calendar import monthrange
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from bs4 import BeautifulSoup
from selenium.webdriver.chrome.service import Service

# 配置日志系统
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('football_crawler.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)

logger = logging.getLogger(__name__)

url = "https://www.lottery.gov.cn/jc/zqsgkj/"

# 配置选项
class Config:
    # 抓取配置
    START_YEAR = 2026
    START_MONTH = 4
    END_YEAR = 2026
    END_MONTH = 4
    MAX_WORKERS = 1  # 线程数
    
    # 数据保存配置
    ENABLE_JSON_SAVE = False
    ENABLE_CSV_SAVE = True
    
    # 数据库配置
    ENABLE_SQL_IMPORT = False
    DB_PATH = "football_lottery.db"
    
    # 邮件配置
    EMAIL_ENABLED = True
    SMTP_SERVER = "smtp.163.com"
    SMTP_PORT = 25
    SMTP_USER = "qilei911@163.com"
    SMTP_PASSWORD = "HW36xk3SyUmv4C6X"
    EMAIL_FROM = "qilei911@163.com"
    EMAIL_TO = ["14744444@qq.com"]
    EMAIL_SUBJECT = "足球赛果数据抓取报告"

# 全局配置实例
config = Config()

# 数据库初始化
def init_database():
    """初始化数据库表结构"""
    if not config.ENABLE_SQL_IMPORT:
        return
    
    try:
        conn = sqlite3.connect(config.DB_PATH)
        cursor = conn.cursor()
        
        # 创建比赛表
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS matches (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            match_date TEXT,
            match_num TEXT UNIQUE,
            league TEXT,
            home_team TEXT,
            handicap TEXT,
            away_team TEXT,
            half_score TEXT,
            full_score TEXT,
            odds_win TEXT,
            odds_draw TEXT,
            odds_lose TEXT,
            status TEXT,
            detail_link TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        ''')
        
        # 创建固定奖金表
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS fixed_bonus (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            match_num TEXT,
            game_type TEXT,
            result TEXT,
            bonus TEXT,
            FOREIGN KEY (match_num) REFERENCES matches(match_num)
        )
        ''')
        
        # 创建赔率历史表
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS odds_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            match_num TEXT,
            game_type TEXT,
            publish_time TEXT,
            win_odds TEXT,
            draw_odds TEXT,
            lose_odds TEXT,
            FOREIGN KEY (match_num) REFERENCES matches(match_num)
        )
        ''')
        
        conn.commit()
        conn.close()
        logger.info("数据库初始化完成")
    except Exception as e:
        logger.error(f"数据库初始化失败: {str(e)}")

# 导入数据到数据库
def import_to_database(match_data):
    """将比赛数据导入到数据库"""
    if not config.ENABLE_SQL_IMPORT:
        return
    
    try:
        conn = sqlite3.connect(config.DB_PATH)
        cursor = conn.cursor()
        
        # 插入比赛基本信息
        match_num = match_data.get('赛事编号', '')
        if not match_num:
            conn.close()
            return
        
        # 检查是否已存在
        cursor.execute("SELECT id FROM matches WHERE match_num = ?", (match_num,))
        if cursor.fetchone():
            # 更新现有记录
            cursor.execute('''
            UPDATE matches SET 
                match_date = ?, league = ?, home_team = ?, handicap = ?, 
                away_team = ?, half_score = ?, full_score = ?, 
                odds_win = ?, odds_draw = ?, odds_lose = ?, 
                status = ?, detail_link = ?
            WHERE match_num = ?
            ''', (
                match_data.get('比赛日期', ''),
                match_data.get('联赛', ''),
                match_data.get('主队', ''),
                match_data.get('让球', ''),
                match_data.get('客队', ''),
                match_data.get('半场比分', ''),
                match_data.get('全场比分', ''),
                match_data.get('胜赔', ''),
                match_data.get('平赔', ''),
                match_data.get('负赔', ''),
                match_data.get('状态', ''),
                match_data.get('详细链接', ''),
                match_num
            ))
        else:
            # 插入新记录
            cursor.execute('''
            INSERT INTO matches (
                match_date, match_num, league, home_team, handicap, 
                away_team, half_score, full_score, odds_win, odds_draw, 
                odds_lose, status, detail_link
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                match_data.get('比赛日期', ''),
                match_num,
                match_data.get('联赛', ''),
                match_data.get('主队', ''),
                match_data.get('让球', ''),
                match_data.get('客队', ''),
                match_data.get('半场比分', ''),
                match_data.get('全场比分', ''),
                match_data.get('胜赔', ''),
                match_data.get('平赔', ''),
                match_data.get('负赔', ''),
                match_data.get('状态', ''),
                match_data.get('详细链接', '')
            ))
        
        # 处理固定奖金数据
        fixed_bonus = match_data.get('固定奖金', {})
        if fixed_bonus:
            # 清除旧的固定奖金数据
            cursor.execute("DELETE FROM fixed_bonus WHERE match_num = ?", (match_num,))
            cursor.execute("DELETE FROM odds_history WHERE match_num = ?", (match_num,))
            
            # 处理游戏开奖结果奖金
            game_result = fixed_bonus.get('游戏开奖结果奖金', {})
            for game_type, data in game_result.items():
                cursor.execute('''
                INSERT INTO fixed_bonus (match_num, game_type, result, bonus)
                VALUES (?, ?, ?, ?)
                ''', (match_num, game_type, data.get('开奖结果', ''), data.get('奖金', '')))
            
            # 处理胜平负固定奖金
            spf_fixed = fixed_bonus.get('胜平负固定奖金', {})
            if spf_fixed:
                # 插入彩果
                cg = spf_fixed.get('彩果', '')
                if cg:
                    cursor.execute('''
                    INSERT INTO fixed_bonus (match_num, game_type, result, bonus)
                    VALUES (?, ?, ?, ?)
                    ''', (match_num, '胜平负彩果', cg, ''))
                # 插入赔率历史
                odds_history = spf_fixed.get('赔率历史', [])
                for odds in odds_history:
                    cursor.execute('''
                    INSERT INTO odds_history (match_num, game_type, publish_time, win_odds, draw_odds, lose_odds)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ''', (match_num, '胜平负', odds.get('发布时间', ''), 
                          odds.get('胜', ''), odds.get('平', ''), odds.get('负', '')))
            
            # 处理让球胜平负固定奖金
            rq_spf_fixed = fixed_bonus.get('让球胜平负固定奖金', {})
            if rq_spf_fixed:
                # 插入彩果
                cg = rq_spf_fixed.get('彩果', '')
                if cg:
                    cursor.execute('''
                    INSERT INTO fixed_bonus (match_num, game_type, result, bonus)
                    VALUES (?, ?, ?, ?)
                    ''', (match_num, '让球胜平负彩果', cg, ''))
                # 插入赔率历史
                odds_history = rq_spf_fixed.get('赔率历史', [])
                for odds in odds_history:
                    cursor.execute('''
                    INSERT INTO odds_history (match_num, game_type, publish_time, win_odds, draw_odds, lose_odds)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ''', (match_num, '让球胜平负', odds.get('发布时间', ''), 
                          odds.get('胜', ''), odds.get('平', ''), odds.get('负', '')))
        
        conn.commit()
        conn.close()
    except Exception as e:
        logger.error(f"数据库导入失败: {str(e)}")
        import traceback
        traceback.print_exc()
        if conn:
            conn.close()

# 发送邮件报告
def send_email_report(successful_months, skipped_months, failed_months, total_matches, total_time):
    """发送邮件报告"""
    if not config.EMAIL_ENABLED:
        return
    
    try:
        # 创建邮件
        msg = MIMEMultipart()
        msg['From'] = config.EMAIL_FROM
        msg['To'] = ', '.join(config.EMAIL_TO)
        msg['Subject'] = config.EMAIL_SUBJECT
        
        # 邮件内容
        body = f"""
        足球赛果数据抓取报告
        =======================================
        抓取时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
        成功抓取: {successful_months} 个月
        跳过(已完成): {skipped_months} 个月
        失败: {failed_months} 个月
        总共抓取: {total_matches} 场比赛
        总耗时: {total_time:.2f} 秒 ({total_time/60:.2f} 分钟)
        数据保存位置: {os.path.abspath('比赛数据')}
        数据库保存位置: {os.path.abspath(config.DB_PATH)}
        =======================================
        抓取范围: {config.START_YEAR}年{config.START_MONTH}月到{config.END_YEAR}年{config.END_MONTH}月
        """
        
        msg.attach(MIMEText(body, 'plain', 'utf-8'))
        
        # 发送邮件
        with smtplib.SMTP(config.SMTP_SERVER, config.SMTP_PORT) as server:
            server.starttls()
            server.login(config.SMTP_USER, config.SMTP_PASSWORD)
            server.send_message(msg)
        
        logger.info("邮件报告发送成功")
    except Exception as e:
        logger.error(f"邮件发送失败: {str(e)}")
        import traceback
        traceback.print_exc()

def extract_fixed_bonus_from_html(html_content):
    """从固定奖金页面HTML中提取数据"""
    soup = BeautifulSoup(html_content, "html.parser")
    all_tables = soup.find_all("table")

    result = {}

    logger.info(f"  找到 {len(all_tables)} 个表格")

    # 表格1：游戏开奖结果奖金
    if len(all_tables) >= 1:
        table1 = all_tables[0]
        game_result = {}
        rows = table1.find_all("tr")
        logger.info(f"  表格1有 {len(rows)} 行")
        for row in rows:
            cells = row.find_all(["td", "th"])
            cell_texts = [cell.get_text(strip=True) for cell in cells if cell.get_text(strip=True)]
            if len(cell_texts) >= 3 and cell_texts[0] not in ["游戏", "开奖结果", "奖金"]:
                game_type = cell_texts[0]
                result_val = cell_texts[1]
                bonus_val = cell_texts[2]
                game_result[game_type] = {
                    "开奖结果": result_val,
                    "奖金": bonus_val
                }
                logger.info(f"    提取到: {game_type} - 开奖结果: {result_val}, 奖金: {bonus_val}")
        result["游戏开奖结果奖金"] = game_result

    # 表格2：胜平负固定奖金
    if len(all_tables) >= 2:
        table2 = all_tables[1]
        spf_fixed = {}
        rows = table2.find_all("tr")

        # 提取彩果
        for row in rows:
            cells = row.find_all(["td", "th"])
            for cell in cells:
                cell_text = cell.get_text(strip=True)
                if "彩果:" in cell_text:
                    cg_match = re.search(r'彩果:([^\s]+)', cell_text)
                    if cg_match:
                        spf_fixed["彩果"] = cg_match.group(1)
                        logger.info(f"    胜平负彩果: {spf_fixed['彩果']}")
                    break

        # 提取赔率历史
        odds_history = []
        for row in rows:
            cells = row.find_all("td")
            cell_texts = [cell.get_text(strip=True) for cell in cells]
            if len(cell_texts) >= 4 and re.match(r'\d{4}-\d{2}-\d{2}', cell_texts[0]):
                odds_history.append({
                    "发布时间": cell_texts[0],
                    "胜": cell_texts[1] if len(cell_texts) > 1 else "",
                    "平": cell_texts[2] if len(cell_texts) > 2 else "",
                    "负": cell_texts[3] if len(cell_texts) > 3 else ""
                })
        if odds_history:
            logger.info(f"    胜平负赔率历史: {len(odds_history)} 条")
            logger.info(f"    最新赔率: {odds_history[-1]}")
        spf_fixed["赔率历史"] = odds_history
        result["胜平负固定奖金"] = spf_fixed

    # 表格3：让球胜平负固定奖金
    if len(all_tables) >= 3:
        table3 = all_tables[2]
        rq_spf_fixed = {}
        rows = table3.find_all("tr")

        # 提取让球和彩果
        for row in rows:
            cells = row.find_all(["td", "th"])
            for cell in cells:
                cell_text = cell.get_text(strip=True)
                if "让球" in cell_text or "彩果:" in cell_text:
                    rq_match = re.search(r'让球([-\d]+)', cell_text)
                    if rq_match:
                        rq_spf_fixed["让球"] = rq_match.group(1)
                        logger.info(f"    让球: {rq_spf_fixed['让球']}")
                    cg_match = re.search(r'彩果:([^\s]+)', cell_text)
                    if cg_match:
                        rq_spf_fixed["彩果"] = cg_match.group(1)
                        logger.info(f"    让球彩果: {rq_spf_fixed['彩果']}")

        # 提取赔率历史
        odds_history = []
        for row in rows:
            cells = row.find_all("td")
            cell_texts = [cell.get_text(strip=True) for cell in cells]
            if len(cell_texts) >= 4 and re.match(r'\d{4}-\d{2}-\d{2}', cell_texts[0]):
                odds_history.append({
                    "发布时间": cell_texts[0],
                    "胜": cell_texts[1] if len(cell_texts) > 1 else "",
                    "平": cell_texts[2] if len(cell_texts) > 2 else "",
                    "负": cell_texts[3] if len(cell_texts) > 3 else ""
                })
        if odds_history:
            logger.info(f"    让球赔率历史: {len(odds_history)} 条")
            logger.info(f"    最新赔率: {odds_history[-1]}")
        rq_spf_fixed["赔率历史"] = odds_history
        result["让球胜平负固定奖金"] = rq_spf_fixed

    return result

def get_month_date_range(year, month):
    """获取指定年月的第一天和最后一天"""
    first_day = datetime(year, month, 1)
    # 获取该月的天数
    _, num_days = monthrange(year, month)
    last_day = datetime(year, month, num_days)
    return first_day, last_day

def is_date_in_range(date_str, start_date, end_date):
    """检查日期是否在指定范围内"""
    try:
        match_date = datetime.strptime(date_str, "%Y-%m-%d")
        return start_date <= match_date <= end_date
    except Exception:
        return False

def get_browser():
    """创建并返回一个浏览器实例"""
    logger.info("开始创建浏览器实例...")
    
    # 尝试使用Chrome浏览器
    try:
        logger.info("尝试启动Chrome浏览器...")
        chrome_options = Options()
        chrome_options.add_argument("--headless")
        chrome_options.add_argument("--disable-gpu")
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-extensions")
        chrome_options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36")
        
        # 直接使用本地Chrome WebDriver（假设已安装在系统PATH中）
        driver = webdriver.Chrome(options=chrome_options)
        logger.info("使用本地Chrome浏览器成功")
        return driver
    except Exception as e:
        logger.error(f"启动Chrome浏览器失败: {str(e)}")
    
    # 尝试使用Firefox作为备选
    try:
        logger.info("尝试启动Firefox浏览器...")
        from selenium.webdriver.firefox.options import Options as FirefoxOptions
        
        firefox_options = FirefoxOptions()
        firefox_options.add_argument("--headless")
        # 直接使用本地Firefox GeckoDriver（假设已安装在系统PATH中）
        driver = webdriver.Firefox(options=firefox_options)
        logger.info("使用本地Firefox浏览器成功")
        return driver
    except Exception as e:
        logger.error(f"启动Firefox浏览器失败: {str(e)}")
    
    # 如果所有浏览器都失败，抛出异常
    raise Exception("无法启动任何浏览器，请检查WebDriver是否正确安装")

# 处理详细链接，只保留2&后面的内容
def process_detail_link(link):
    if isinstance(link, str):
        if '2&' in link:
            parts = link.split('2&', 1)
            if len(parts) > 1:
                return parts[1]
    return link

# 处理比分格式，确保是正确的格式（如：1:1）
def process_score(score):
    if isinstance(score, str):
        # 移除可能的空格和特殊字符
        score = score.strip()
        # 确保格式是数字:数字
        if ':' in score:
            parts = score.split(':')
            if len(parts) == 2:
                # 确保两边都是数字
                if parts[0].isdigit() and parts[1].isdigit():
                    return score
    # 如果格式不正确，返回空字符串
    return ''

def crawl_football_lottery_for_date(target_date):
    """抓取指定日期的数据"""
    # 日期范围为目标日期当天
    target_date_str = target_date.strftime("%Y-%m-%d")
    
    logger.info(f"\n{'=' * 80}")
    logger.info(f"开始抓取 {target_date_str} 的数据")
    logger.info(f"日期范围: {target_date_str} 至 {target_date_str}")
    logger.info(f"{'=' * 80}")
    
    driver = None
    detail_driver = None
    
    try:
        # 启动浏览器
        driver = get_browser()
        driver.get(url)
        
        # 等待页面加载完成
        logger.info("等待页面加载...")
        WebDriverWait(driver, 30).until(
            EC.presence_of_element_located((By.ID, "start_date")))
        # 输入开始日期
        logger.info(f"输入开始日期: {target_date_str}")
        start_date_input = driver.find_element(By.ID, "start_date")
        start_date_input.clear()
        start_date_input.send_keys(target_date_str)
        # 输入结束日期
        logger.info(f"输入结束日期: {target_date_str}")
        end_date_input = driver.find_element(By.ID, "end_date")
        end_date_input.clear()
        end_date_input.send_keys(target_date_str)
        # 点击开始查询按钮
        logger.info("点击开始查询按钮...")
        # 查找包含"开始查询"的元素
        search_button = driver.find_element(By.XPATH, "//*[contains(text(), '开始查询')]")
        search_button.click()
        
        # 等待查询结果加载
        logger.info("等待查询结果加载...")
        time.sleep(3)
        
        # 等待比赛列表出现
        WebDriverWait(driver, 30).until(
            EC.presence_of_element_located((By.ID, "matchList"))
        )
        # 等待额外时间确保数据完全加载
        time.sleep(3)
        
        # 收集所有页面的比赛数据
        all_match_data = []  # 直接存储提取的数据，而不是WebElement对象
        current_page = 1
        max_pages = 50  # 设置最大页数限制，防止无限循环
        
        # 获取总比赛数
        total_matches = 0
        try:
            # 查找包含总比赛数的元素
            pagination_info = driver.find_element(By.CLASS_NAME, "m-page")
            pagination_text = pagination_info.text
            match = re.search(r'查询结果：有(\d+)场赛事符合条件', pagination_text)
            if match:
                total_matches = int(match.group(1))
                logger.info(f"  总比赛数: {total_matches}")
                # 计算需要的页数
                expected_pages = (total_matches + 29) // 30  # 每页30场
                logger.info(f"  预计页数: {expected_pages}")
                max_pages = min(max_pages, expected_pages)
        except Exception as e:
            logger.error(f"  获取总比赛数失败: {str(e)}")
        
        # 循环处理所有页面
        while current_page <= max_pages:
            try:
                logger.info(f"\n  处理第 {current_page} 页")
                
                # 等待表格加载
                WebDriverWait(driver, 20).until(
                    EC.presence_of_element_located((By.TAG_NAME, "tbody"))
                )
                
                # 获取当前页的所有行
                match_list = driver.find_element(By.ID, "matchList")
                table = match_list.find_element(By.TAG_NAME, "table")
                tbody = table.find_element(By.TAG_NAME, "tbody")
                rows = tbody.find_elements(By.TAG_NAME, "tr")
                
                # 跳过表头（如果有的话）
                if rows and rows[0].find_elements(By.TAG_NAME, "th"):
                    rows = rows[1:]
                
                # 立即提取当前页的数据，而不是保存元素引用
                page_match_count = 0
                for row in rows:
                    try:
                        # 提取每一行的单元格数据
                        cells = row.find_elements(By.TAG_NAME, "td")
                        if len(cells) >= 12:
                            # 提取所有需要的数据
                            match_date = cells[0].text.strip()
                            match_num = cells[1].text.strip()
                            league = cells[2].text.strip()
                            vs_info = cells[3].text.strip()
                            half_score = process_score(cells[4].text.strip())
                            full_score = process_score(cells[5].text.strip())
                            odds_win = cells[6].text.strip()
                            odds_draw = cells[7].text.strip()
                            odds_lose = cells[8].text.strip()
                            status = cells[9].text.strip()
                            
                            # 提取详细信息链接
                            detail_link = ""
                            try:
                                detail_elements = cells[11].find_elements(By.TAG_NAME, "a")
                                for element in detail_elements:
                                    if "析" in element.text:
                                        detail_link = process_detail_link(element.get_attribute("href"))
                                        break
                            except Exception:
                                pass
                            
                            # 存储提取的数据
                            match_data = {
                                'match_date': match_date,
                                'match_num': match_num,
                                'league': league,
                                'vs_info': vs_info,
                                'half_score': half_score,
                                'full_score': full_score,
                                'odds_win': odds_win,
                                'odds_draw': odds_draw,
                                'odds_lose': odds_lose,
                                'status': status,
                                'detail_link': detail_link
                            }
                            all_match_data.append(match_data)
                            page_match_count += 1
                    except Exception as e:
                        logger.error(f"    提取行数据失败: {str(e)}")
                        continue
                
                logger.info(f"  第 {current_page} 页: 找到 {page_match_count} 场比赛")
                
                # 如果是最后一页，结束循环
                if current_page >= max_pages:
                    logger.info(f"  已处理到最后一页 (第 {current_page} 页)")
                    break
                
                # 滚动页面到底部，确保分页控件可见
                driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                time.sleep(2)
                
                # 检查jcSgkj对象是否存在
                jcSgkj_exists = driver.execute_script("return typeof jcSgkj !== 'undefined';")
                if not jcSgkj_exists:
                    logger.info("  jcSgkj对象不存在，结束分页")
                    break
                
                # 检查getDataClickPage方法是否存在
                method_exists = driver.execute_script("return typeof jcSgkj.getDataClickPage === 'function';")
                if not method_exists:
                    logger.info("  getDataClickPage方法不存在，结束分页")
                    break
                
                # 直接调用分页函数
                next_page = current_page + 1
                logger.info(f"  调用分页函数 jcSgkj.getDataClickPage({next_page})")
                driver.execute_script(f"jcSgkj.getDataClickPage({next_page});")
                
                # 等待页面加载
                logger.info(f"  等待第 {next_page} 页加载...")
                time.sleep(3)  # 增加等待时间
                
                # 等待比赛列表重新出现
                WebDriverWait(driver, 20).until(
                    EC.presence_of_element_located((By.ID, "matchList"))
                )
                
                # 等待表格行元素加载完成
                WebDriverWait(driver, 15).until(
                    EC.presence_of_element_located((By.XPATH, "//*[@id='matchList']/table/tbody/tr"))
                )
                
                current_page = next_page
                
            except Exception as e:
                logger.error(f"  翻页处理失败: {str(e)}")
                import traceback
                traceback.print_exc()
                # 继续尝试下一页，而不是直接中断
                current_page += 1
                logger.info(f"  尝试下一页: {current_page}")
                continue
        
        logger.info(f"找到总共 {len(all_match_data)} 场比赛")
        
        # 关闭主浏览器
        if driver:
            driver.quit()
            driver = None
        
        # 处理数据并保存
        return process_and_save_data(all_match_data, target_date.year, target_date.month, target_date_str, target_date_str)
        
    except Exception as e:
        logger.error(f"\n{target_date_str} 抓取失败: {str(e)}")
        import traceback
        traceback.print_exc()
        return 0
    finally:
        # 确保浏览器关闭
        if driver:
            try:
                driver.quit()
            except Exception:
                pass

def get_fixed_bonus(driver, detail_link):
    """从详细页面获取固定奖金数据"""
    try:
        # 构建完整的URL
        if detail_link.startswith('mid='):
            full_url = f"https://www.sporttery.cn/jc/zqdz/index.html?showType=3&{detail_link}"
        else:
            full_url = f"https://www.sporttery.cn/jc/zqdz/index.html?showType=3&mid={detail_link}"
        logger.info(f"  打开详细页面: {full_url}")
        
        # 打开详细页面
        driver.set_page_load_timeout(30)
        driver.set_script_timeout(30)
        driver.get(full_url)
        
        # 等待页面加载
        logger.info("  等待页面加载...")
        try:
            WebDriverWait(driver, 15).until(lambda d: True)
        except Exception as e:
            logger.warning(f"  等待页面加载时出错: {str(e)}")
        
        # 额外等待确保动态内容加载
        logger.info("  额外等待3秒...")
        time.sleep(3)
        
        # 获取页面HTML
        page_html = driver.page_source
        logger.info(f"  页面HTML长度: {len(page_html)} 字符")
        
        # 检查是否包含模板代码
        if "{{FBonus" in page_html:
            logger.warning("  页面包含模板代码，说明JavaScript未正确执行！")
            # 再等待3秒
            logger.info("  再次等待3秒...")
            time.sleep(3)
            page_html = driver.page_source
        else:
            logger.info("  页面不包含模板代码，JavaScript已正确执行")
        
        # 检查页面内容
        if "固定奖金" in page_html:
            logger.info("  页面包含'固定奖金'文本")
        else:
            logger.warning("  页面不包含'固定奖金'文本")
        
        # 提取固定奖金数据
        fixed_odds = extract_fixed_bonus_from_html(page_html)
        
        # 保存HTML用于调试
        mid = detail_link.split('=')[-1] if '=' in detail_link else detail_link
        debug_file = f"debug_{mid}.html"
        with open(debug_file, 'w', encoding='utf-8') as f:
            f.write(page_html)
        logger.info(f"  调试HTML已保存到: {debug_file}")
        
        logger.info(f"  提取结果: {fixed_odds}")
        return fixed_odds
    except Exception as e:
        logger.error(f"  提取固定奖金失败: {str(e)}")
        import traceback
        traceback.print_exc()
        # 保存调试HTML
        try:
            debug_file = f"debug_detail_{time.strftime('%Y%m%d_%H%M%S')}.html"
            with open(debug_file, 'w', encoding='utf-8') as f:
                f.write(driver.page_source)
            logger.info(f"  调试HTML已保存到: {debug_file}")
        except Exception:
            pass
        return {}

def process_and_save_data(all_match_data, year, month, first_day_str, last_day_str):
    """处理数据并保存"""
    # 统一的CSV文件路径 - 保存到桌面的比赛数据文件夹
    desktop_path = os.path.join(os.path.expanduser("~"), "Desktop")
    save_dir = os.path.join(desktop_path, "比赛数据")
    if not os.path.exists(save_dir):
        os.makedirs(save_dir)
    unified_csv_file = os.path.join(save_dir, "足球数据.CSV")
    
    # 解析并保存数据
    json_data = []
    
    logger.info(f"处理查询到的比赛数据:")
    
    # 先处理所有基本信息，提取需要获取固定奖金的链接
    matches_with_detail = []
    match_count = 0
    
    for match_data in all_match_data:
        try:
            match_date = match_data['match_date']
            
            logger.info(f"  处理: {match_date}")
            match_count += 1
            
            match_num = match_data['match_num']
            league = match_data['league']
            
            # 解析对阵信息（主队和客队）
            vs_info = match_data['vs_info']
            if "VS" in vs_info:
                home_away = vs_info.split("VS")
                home_info = home_away[0].strip()
                away_team = home_away[1].strip()
                
                # 提取主队名称和让球信息
                if "(" in home_info and ")" in home_info:
                    handicap_match = re.search(r'\((.*?)\)', home_info)
                    if handicap_match:
                        handicap = handicap_match.group(1)
                        home_team = home_info.replace(f"({handicap})", "").strip()
                    else:
                        home_team = home_info
                        handicap = ""
                else:
                    home_team = home_info
                    handicap = ""
            else:
                home_team = vs_info
                away_team = ""
                handicap = ""
            
            half_score = match_data['half_score']
            full_score = match_data['full_score']
            odds_win = match_data['odds_win']
            odds_draw = match_data['odds_draw']
            odds_lose = match_data['odds_lose']
            status = match_data['status']
            detail_link = match_data['detail_link']
            
            # 构建单场比赛的JSON对象
            match_json = {
                "比赛日期": match_date,
                "赛事编号": match_num,
                "联赛": league,
                "主队": home_team,
                "让球": handicap,
                "客队": away_team,
                "半场比分": half_score,
                "全场比分": full_score,
                "胜赔": odds_win,
                "平赔": odds_draw,
                "负赔": odds_lose,
                "状态": status,
                "详细链接": detail_link,
                "固定奖金": {}
            }
            
            if detail_link:
                matches_with_detail.append((match_json, detail_link))
            else:
                # 导入到数据库
                import_to_database(match_json)
                json_data.append(match_json)
                
        except Exception as e:
                logger.error(f"处理比赛行失败: {str(e)}")
                import traceback
                traceback.print_exc()
    
    # 批量处理固定奖金数据
    if matches_with_detail:
        logger.info(f"\n开始处理固定奖金数据，共 {len(matches_with_detail)} 场比赛")
        
        # 线程数配置，默认10
        thread_count = 10
        
        # 定义处理单场比赛的函数
        def process_match(match_info):
            match_json, detail_link = match_info
            try:
                # 为每个线程创建一个浏览器实例
                driver = get_browser()
                logger.info(f"  处理比赛: {match_json['赛事编号']}")
                fixed_odds = get_fixed_bonus(driver, detail_link)
                match_json["固定奖金"] = fixed_odds
                
                # 导入到数据库
                import_to_database(match_json)
                
                # 关闭浏览器
                try:
                    driver.quit()
                except Exception:
                    pass
                
                return match_json
            except Exception as e:
                logger.error(f"  处理比赛 {match_json.get('赛事编号', '未知')} 失败: {str(e)}")
                # 尝试关闭浏览器
                try:
                    if 'driver' in locals():
                        driver.quit()
                except Exception:
                    pass
                return None
        
        # 使用线程池处理
        with concurrent.futures.ThreadPoolExecutor(max_workers=thread_count) as executor:
            # 提交所有任务
            future_to_match = {executor.submit(process_match, match_info): match_info for match_info in matches_with_detail}
            
            # 收集结果
            for future in concurrent.futures.as_completed(future_to_match):
                match_info = future_to_match[future]
                try:
                    result = future.result()
                    if result:
                        json_data.append(result)
                except Exception as e:
                    logger.error(f"  线程执行失败: {str(e)}")
                    import traceback
                    traceback.print_exc()
    
    # 保存为CSV文件（统一到一个文件）
    if config.ENABLE_CSV_SAVE:
        # 检查文件是否已存在，决定是否需要写入表头
        file_exists = os.path.exists(unified_csv_file)
        
        # 无论文件是否存在，都重新创建文件并写入正确的表头
        with open(unified_csv_file, 'w', newline='', encoding='utf-8-sig') as f:
            # 定义CSV字段 - 完全按照用户要求的格式
            fieldnames = [
                '比赛日期', '赛事编号', '联赛', '主队', '让球', '客队',
                '半场比分', '全场比分', '状态', '详细链接',
                '胜平负_结果', '胜平负_奖金', '让球_结果', '让球_奖金',
                '比分_结果', '比分_奖金', '总进球_结果', '总进球_奖金',
                '半全场_结果', '半全场_奖金',
                '彩果', '赔率_胜', '赔率_平', '赔率_负', '赔率发布时间',
                '让球_结果', '让球_彩果', '让球赔率_胜', '让球赔率_平', '让球赔率_负', '让球赔率_发布时间'
            ]
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            # 写入表头
            writer.writeheader()
            
            for match in json_data:
                # 提取固定奖金数据
                fixed_bonus = match.get('固定奖金', {})
                game_result = fixed_bonus.get('游戏开奖结果奖金', {})
                spf_fixed = fixed_bonus.get('胜平负固定奖金', {})
                rq_fixed = fixed_bonus.get('让球胜平负固定奖金', {})
                
                # 游戏开奖结果奖金
                spf_res = game_result.get('胜平负', {}).get('开奖结果', '')
                spf_bonus = game_result.get('胜平负', {}).get('奖金', '')
                rq_res = game_result.get('让球胜平负', {}).get('开奖结果', '')
                rq_bonus = game_result.get('让球胜平负', {}).get('奖金', '')
                score_res = game_result.get('比分', {}).get('开奖结果', '')
                score_bonus = game_result.get('比分', {}).get('奖金', '')
                total_res = game_result.get('总进球', {}).get('开奖结果', '')
                total_bonus = game_result.get('总进球', {}).get('奖金', '')
                half_res = game_result.get('半全场胜平负', {}).get('开奖结果', '')
                half_bonus = game_result.get('半全场胜平负', {}).get('奖金', '')
                
                # 胜平负固定奖金
                spf_cg = spf_fixed.get('彩果', '')
                spf_history = spf_fixed.get('赔率历史', [])
                
                # 让球胜平负固定奖金
                rq_cg = rq_fixed.get('彩果', '')
                rq_handicap = rq_fixed.get('让球', '')
                rq_history = rq_fixed.get('赔率历史', [])
                
                # 修正比分格式
                def fix_score(score):
                    if isinstance(score, str) and ':' in score:
                        parts = score.split(':')
                        if len(parts) == 2:
                            return f"{int(parts[0])}:{int(parts[1])}"
                    return score
                
                # 修正日期格式
                def fix_date(date_str):
                    if isinstance(date_str, str):
                        # 将 - 替换为 /
                        if '-' in date_str:
                            parts = date_str.split('-')
                            if len(parts) == 3:
                                return f"{parts[0]}/{parts[1]}/{parts[2]}"
                        # 确保格式正确
                        elif '/' in date_str:
                            parts = date_str.split('/')
                            if len(parts) == 3:
                                return f"{parts[0]}/{parts[1]}/{parts[2]}"
                    return date_str
                
                # 提取基本字段
                base_row = {
                    '比赛日期': fix_date(match.get('比赛日期', '')),
                    '赛事编号': match.get('赛事编号', ''),
                    '联赛': match.get('联赛', ''),
                    '主队': match.get('主队', ''),
                    '让球': match.get('让球', ''),
                    '客队': match.get('客队', ''),
                    '半场比分': fix_score(match.get('半场比分', '')),
                    '全场比分': fix_score(match.get('全场比分', '')),
                    '状态': match.get('状态', ''),
                    '详细链接': match.get('详细链接', ''),
                    '胜平负_结果': spf_res,
                    '胜平负_奖金': spf_bonus,
                    '让球_结果': rq_res,
                    '让球_奖金': rq_bonus,
                    '比分_结果': fix_score(score_res),
                    '比分_奖金': score_bonus,
                    '总进球_结果': total_res,
                    '总进球_奖金': total_bonus,
                    '半全场_结果': half_res,
                    '半全场_奖金': half_bonus,
                    '彩果': spf_cg,
                    '让球_结果': rq_handicap,
                    '让球_彩果': rq_cg
                }
                
                # 处理赔率历史数据
                if spf_history and rq_history:
                    # 确保两个历史记录长度相同，如果不同则取较短的
                    min_length = min(len(spf_history), len(rq_history))
                    for i in range(min_length):
                        spf_item = spf_history[i]
                        rq_item = rq_history[i]
                        
                        # 创建完整的行数据
                        row = base_row.copy()
                        row.update({
                            '赔率_胜': spf_item.get('胜', ''),
                            '赔率_平': spf_item.get('平', ''),
                            '赔率_负': spf_item.get('负', ''),
                            '赔率发布时间': spf_item.get('发布时间', ''),
                            '让球赔率_胜': rq_item.get('胜', ''),
                            '让球赔率_平': rq_item.get('平', ''),
                            '让球赔率_负': rq_item.get('负', ''),
                            '让球赔率_发布时间': rq_item.get('发布时间', '')
                        })
                        writer.writerow(row)
                elif spf_history:
                    # 只有胜平负赔率历史
                    for spf_item in spf_history:
                        row = base_row.copy()
                        row.update({
                            '赔率_胜': spf_item.get('胜', ''),
                            '赔率_平': spf_item.get('平', ''),
                            '赔率_负': spf_item.get('负', ''),
                            '赔率发布时间': spf_item.get('发布时间', ''),
                            '让球赔率_胜': '',
                            '让球赔率_平': '',
                            '让球赔率_负': '',
                            '让球赔率_发布时间': ''
                        })
                        writer.writerow(row)
                elif rq_history:
                    # 只有让球胜平负赔率历史
                    for rq_item in rq_history:
                        row = base_row.copy()
                        row.update({
                            '赔率_胜': '',
                            '赔率_平': '',
                            '赔率_负': '',
                            '赔率发布时间': '',
                            '让球赔率_胜': rq_item.get('胜', ''),
                            '让球赔率_平': rq_item.get('平', ''),
                            '让球赔率_负': rq_item.get('负', ''),
                            '让球赔率_发布时间': rq_item.get('发布时间', '')
                        })
                        writer.writerow(row)
                else:
                    # 没有赔率历史，只写入一条记录
                    row = base_row.copy()
                    row.update({
                        '赔率_胜': '',
                        '赔率_平': '',
                        '赔率_负': '',
                        '赔率发布时间': '',
                        '让球赔率_胜': '',
                        '让球赔率_平': '',
                        '让球赔率_负': '',
                        '让球赔率_发布时间': ''
                    })
                    writer.writerow(row)
        logger.info(f"  - 数据已保存到: {unified_csv_file}")
    
    logger.info(f"\n{year}年{month}月 抓取完成！")
    logger.info(f"  - 日期范围: {first_day_str} 至 {last_day_str}")
    logger.info(f"  - 共处理 {match_count} 场比赛")
    
    return match_count

def crawl_historical_data():
    """抓取系统日期前一天的比赛数据"""
    logger.info("开始抓取历史数据...")
    
    # 保存目录 - 桌面的比赛数据文件夹
    desktop_path = os.path.join(os.path.expanduser("~"), "Desktop")
    save_dir = os.path.join(desktop_path, "比赛数据")
    if not os.path.exists(save_dir):
        os.makedirs(save_dir)
    
    # 统计信息
    total_matches = 0
    successful_days = 0
    failed_days = 0
    
    # 记录开始时间
    start_time = time.time()
    
    # 获取前一天的日期
    yesterday = datetime.now() - timedelta(days=1)
    logger.info(f"抓取日期: {yesterday.strftime('%Y-%m-%d')}")
    logger.info(f"{'=' * 80}")
    
    # 抓取前一天的数据
    try:
        match_count = crawl_football_lottery_for_date(yesterday)
        if match_count > 0:
            total_matches += match_count
            successful_days += 1
            logger.info(f"✓ {yesterday.strftime('%Y-%m-%d')} 抓取完成，{match_count} 场比赛")
        else:
            failed_days += 1
            logger.warning(f"✗ {yesterday.strftime('%Y-%m-%d')} 抓取失败")
    except Exception as e:
        logger.error(f"处理 {yesterday.strftime('%Y-%m-%d')} 时出错: {str(e)}")
        failed_days += 1
    
    # 抓取完后休息一段时间，避免被封禁
    logger.info("  休息3秒后继续...")
    time.sleep(3)
    
    # 计算总耗时
    end_time = time.time()
    total_time = end_time - start_time
    
    # 输出总结
    logger.info(f"\n{'=' * 80}")
    logger.info("历史数据抓取完成！")
    logger.info(f"{'=' * 80}")
    logger.info(f"- 成功抓取: {successful_days} 天")
    logger.info(f"- 失败: {failed_days} 天")
    logger.info(f"- 总共抓取: {total_matches} 场比赛")
    logger.info(f"- 总耗时: {total_time:.2f} 秒 ({total_time/60:.2f} 分钟)")
    logger.info(f"- 数据保存位置: {os.path.abspath(save_dir)}")
    
    # 发送邮件报告
    send_email_report(successful_days, 0, failed_days, total_matches, total_time)
    
    # 删除所有debug网页
    logger.info("删除所有debug网页...")
    import glob
    debug_files = glob.glob("debug_*.html")
    for debug_file in debug_files:
        try:
            os.remove(debug_file)
            logger.info(f"  删除: {debug_file}")
        except Exception as e:
            logger.error(f"  删除 {debug_file} 失败: {str(e)}")
    logger.info(f"共删除 {len(debug_files)} 个debug网页")

if __name__ == "__main__":
    crawl_historical_data()