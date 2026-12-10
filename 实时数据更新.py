import os
import re
import json
from datetime import datetime
from typing import List, Dict

import pandas as pd
from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service

COLOR_RED = '\033[91m'
COLOR_GREEN = '\033[92m'
COLOR_YELLOW = '\033[93m'
COLOR_RESET = '\033[0m'

def extract_decimal_string(s: str) -> List[str]:
    matches = re.findall(r'\d+\.\d{2}', s)
    return matches

def color_odds_by_symbol(odds_val: str, symbol: str) -> str:
    try:
        float(odds_val)
    except:
        return str(odds_val)
    
    if symbol == '↑':
        return f"{COLOR_RED}{odds_val}{COLOR_RESET}"
    elif symbol == '→':
        return f"{COLOR_YELLOW}{odds_val}{COLOR_RESET}"
    elif symbol == '↓':
        return f"{COLOR_GREEN}{odds_val}{COLOR_RESET}"
    else:
        return str(odds_val)

def get_browser():
    """创建并返回一个浏览器实例（强制使用本地浏览器和驱动）"""
    print("开始创建浏览器实例...")
    
    # 强制使用本地已有的Chrome浏览器和ChromeDriver
    chrome_binary_path = r"C:\Users\Administrator\.wdm\drivers\chromedriver\win64\Chrome\App\chrome.exe"
    chromedriver_path = r"C:\Users\Administrator\.wdm\drivers\chromedriver\win64\Chrome\chromedriver.exe"
    
    # 检查文件是否存在
    if not os.path.exists(chrome_binary_path):
        raise Exception(f"Chrome浏览器不存在: {chrome_binary_path}")
    if not os.path.exists(chromedriver_path):
        raise Exception(f"ChromeDriver不存在: {chromedriver_path}")
    
    try:
        print("尝试启动Chrome浏览器...")
        print(f"使用Chrome浏览器: {chrome_binary_path}")
        print(f"使用ChromeDriver: {chromedriver_path}")
        
        options = Options()
        # 使用有界面模式以提高稳定性
        options.add_argument("--disable-gpu")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-extensions")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--remote-debugging-port=0")
        options.add_argument("--window-size=1920,1080")
        options.add_argument("--start-maximized")
        options.add_argument("--disable-popup-blocking")
        options.add_argument("--disable-infobars")
        options.add_argument("--disable-notifications")
        options.add_argument("--disable-default-apps")
        options.add_argument("--disable-background-timer-throttling")
        options.add_argument("--disable-renderer-backgrounding")
        options.add_argument("--disable-backgrounding-occluded-windows")
        options.add_argument("--disable-ipc-flooding-protection")
        options.add_argument("--disable-features=TranslateUI,BlinkGenPropertyTrees")
        options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/147.0.0.0 Safari/537.36")
        
        # 设置临时用户数据目录
        import tempfile
        user_data_dir = tempfile.mkdtemp(prefix="chrome_user_data_")
        options.add_argument(f"--user-data-dir={user_data_dir}")
        print(f"设置用户数据目录: {user_data_dir}")
        
        # 显式指定Chrome浏览器路径
        options.binary_location = chrome_binary_path
        
        # 使用指定的ChromeDriver
        service = Service(chromedriver_path)
        driver = webdriver.Chrome(service=service, options=options)
        
        # 增加启动后的等待时间
        import time
        time.sleep(2)
        
        # 设置页面加载超时
        driver.set_page_load_timeout(60)
        
        print("Chrome浏览器启动成功！")
        return driver
        
    except Exception as e:
        print(f"启动浏览器失败: {str(e)}")
        raise

class LotterySpider:
    def __init__(self):
        self.base_url = "https://www.sporttery.cn/jc/jsq/zqspf/"
    
    def get_html(self) -> str:
        driver = get_browser()
        try:
            driver.get(self.base_url)
            import time
            time.sleep(5)
            return driver.page_source
        finally:
            driver.quit()
    
    def extract_update_time(self, html: str) -> str:
        soup = BeautifulSoup(html, 'html.parser')
        time_span = soup.find('span', id='updateTime')
        if time_span:
            return time_span.get_text(strip=True)
        return ""
    
    def parse_match_row(self, tr) -> Dict:
        try:
            tds = tr.find_all('td')
            if len(tds) < 6:
                return None
            
            match_id_td = tds[0]
            match_id_text = match_id_td.get_text(strip=True)
            weekday_match = re.search(r'(周[一二三四五六日])', match_id_text)
            num_match = re.search(r'(\d+)', match_id_text)
            weekday = weekday_match.group(1) if weekday_match else ""
            match_no = num_match.group(1) if num_match else ""
            
            league_td = tds[1]
            league = league_td.get_text(strip=True)
            
            datetime_td = tds[2]
            datetime_text = datetime_td.get_text(strip=True)
            date = ""
            time = ""
            if len(datetime_text) >= 7:
                date = datetime_text[:5]
                time = datetime_text[5:]
            
            vs_td = tds[3]
            vs_text = vs_td.get_text(strip=True)
            home_team = ""
            away_team = ""
            
            if 'VS' in vs_text:
                parts = vs_text.split('VS')
                if len(parts) >= 2:
                    home_team = parts[0].strip()
                    away_team = parts[1].strip()
            
            handicap = "0"
            handicap_td = tds[4]
            handicap_div = handicap_td.find('div', class_='hhadGL')
            if handicap_div:
                handicap_text = handicap_div.get_text(strip=True)
                if handicap_text and handicap_text != "未开售":
                    handicap = handicap_text
            
            odds_td = tds[5]
            
            def get_change_symbol(span):
                classes = span.get('class', [])
                if 'oddsItemUp' in classes:
                    return '↑'
                elif 'oddsItemDown' in classes:
                    return '↓'
                else:
                    return '→'
            
            spf_odds = [("", "→"), ("", "→"), ("", "→")]
            spf_div = odds_td.find('div', class_='hadOdds')
            if spf_div:
                spans = spf_div.find_all('span')
                for i in range(min(3, len(spans))):
                    text = spans[i].get_text(strip=True)
                    if text and text != "--":
                        spf_odds[i] = (text, get_change_symbol(spans[i]))
            
            rqspf_odds = [("", "→"), ("", "→"), ("", "→")]
            rqspf_div = odds_td.find('div', class_='hhadOdds')
            if rqspf_div:
                spans = rqspf_div.find_all('span')
                for i in range(min(3, len(spans))):
                    text = spans[i].get_text(strip=True)
                    if text and text != "--":
                        rqspf_odds[i] = (text, get_change_symbol(spans[i]))
            
            mid = tr.get('id', '').replace('list_', '')
            
            return {
                "weekday": weekday,
                "match_no": match_no,
                "match_id": f"{weekday}{match_no}",
                "_mid": mid,
                "date": date,
                "league": league,
                "time": time,
                "home_team": home_team,
                "away_team": away_team,
                "handicap": handicap,
                "spf_win": spf_odds[0][0],
                "spf_win_change": spf_odds[0][1],
                "spf_draw": spf_odds[1][0],
                "spf_draw_change": spf_odds[1][1],
                "spf_lose": spf_odds[2][0],
                "spf_lose_change": spf_odds[2][1],
                "rqspf_win": rqspf_odds[0][0],
                "rqspf_win_change": rqspf_odds[0][1],
                "rqspf_draw": rqspf_odds[1][0],
                "rqspf_draw_change": rqspf_odds[1][1],
                "rqspf_lose": rqspf_odds[2][0],
                "rqspf_lose_change": rqspf_odds[2][1],
            }
        except Exception as e:
            print(f"解析行时出错: {e}")
            return None
    
    def parse_matches(self, html: str) -> List[Dict]:
        matches = []
        soup = BeautifulSoup(html, 'html.parser')
        
        match_rows = soup.find_all('tr', id=re.compile(r'list_\d+'))
        for row in match_rows:
            match = self.parse_match_row(row)
            if match:
                matches.append(match)
        
        matches.sort(key=lambda x: (x.get('weekday', ''), x.get('match_no', '')))
        return matches
    
    def get_save_folder(self):
        desktop = os.path.join(os.path.expanduser("~"), "Desktop")
        save_folder = os.path.join(desktop, "比赛数据")
        if not os.path.exists(save_folder):
            os.makedirs(save_folder)
        return save_folder
    
    def get_column_mappings(self):
        csv_columns_order = [
            '比赛序号', '赛事', '时间', '主队', '客队', '让球',
            '让胜', 'rwin', '让平', 'rdraw', '让负', 'rloes',
            '胜', 'win', '平', 'draw', '负', 'lose',
            '发布时间'
        ]
        to_csv_header = {
            'match_id': '比赛序号', 'league': '赛事', 'time': '时间',
            'home_team': '主队', 'away_team': '客队', 'handicap': '让球',
            'rqspf_win': '让胜', 'rqspf_win_change': 'rwin',
            'rqspf_draw': '让平', 'rqspf_draw_change': 'rdraw',
            'rqspf_lose': '让负', 'rqspf_lose_change': 'rloes',
            'spf_win': '胜', 'spf_win_change': 'win',
            'spf_draw': '平', 'spf_draw_change': 'draw',
            'spf_lose': '负', 'spf_lose_change': 'lose',
            'first_seen': '首次发布', 'last_updated': '最后发布'
        }
        to_internal = {v: k for k, v in to_csv_header.items()}
        return to_csv_header, to_internal, csv_columns_order
    
    def load_existing_data(self, file_type: str = "csv") -> Dict[str, Dict]:
        save_folder = self.get_save_folder()
        _, to_internal, _ = self.get_column_mappings()
        existing_ver = {}
        
        filepath = os.path.join(save_folder, "实时数据更新.csv")
        if os.path.exists(filepath):
            try:
                df = pd.read_csv(filepath, encoding='utf-8-sig')
                df = df.rename(columns=to_internal)
                records = []
                for _, row in df.iterrows():
                    match_dict = row.to_dict()
                    for k in list(match_dict.keys()):
                        v = match_dict[k]
                        if isinstance(v, float) and pd.isna(v):
                            match_dict[k] = ""
                        else:
                            match_dict[k] = str(v) if not isinstance(v, str) else v
                    records.append(match_dict)
                
                by_id = {}
                for rec in records:
                    mid = str(rec.get('match_id', ''))
                    if mid:
                        if mid not in by_id: by_id[mid] = []
                        by_id[mid].append(rec)
                
                for mid, recs in by_id.items():
                    if len(recs) == 2:
                        first_rec = recs[0].copy()
                        last_rec = recs[1].copy()
                    else:
                        first_rec = recs[0].copy()
                        last_rec = recs[0].copy()
                    
                    pub_time = str(last_rec.get('发布时间', ''))
                    if '发布时间' in first_rec:
                        del first_rec['发布时间']
                    if '发布时间' in last_rec:
                        del last_rec['发布时间']
                    
                    last_rec['first_seen'] = pub_time
                    last_rec['last_updated'] = pub_time
                    first_rec['first_seen'] = pub_time
                    first_rec['last_updated'] = pub_time
                    
                    existing_ver[mid] = {"first": first_rec, "last": last_rec}
                
                print(f"OK 读取历史CSV数据: {len(existing_ver)} 场 (单行模式兼容旧双行)")
            except Exception as e:
                print(f"  读取历史CSV失败: {e}")
        
        return existing_ver
    
    def fetch_publish_times_for_matches(self, matches: List[Dict]):
        if not matches:
            return
        
        driver = get_browser()
        driver.set_page_load_timeout(20)
        
        for m in matches:
            mid = m.get('_mid')
            if not mid:
                continue
            
            try:
                url = f"https://www.sporttery.cn/jc/zqdz/index.html?showType=3&mid={mid}"
                driver.get(url)
                
                import time
                time.sleep(3)
                
                soup = BeautifulSoup(driver.page_source, 'html.parser')
                tables = soup.find_all('table')
                
                first_snapshot = {}
                official_last_t = ""
                
                if len(tables) >= 2:
                    spf_table = tables[1]
                    rows = spf_table.find_all('tr')
                    
                    if len(rows) >= 2:
                        first_row_tds = [td.get_text(strip=True) for td in rows[1].find_all('td') if td.get_text(strip=True)]
                        if len(first_row_tds) >= 4:
                            first_snapshot['first_seen'] = first_row_tds[0]
                            first_snapshot['spf_win'] = first_row_tds[1]
                            first_snapshot['spf_draw'] = first_row_tds[2]
                            first_snapshot['spf_lose'] = first_row_tds[3]
                    
                    if len(rows) >= 2:
                        last_row_tds = [td.get_text(strip=True) for td in rows[-1].find_all('td') if td.get_text(strip=True)]
                        if last_row_tds:
                            official_last_t = last_row_tds[0]
                
                if len(tables) >= 3:
                    rqspf_table = tables[2]
                    rows = rqspf_table.find_all('tr')
                    
                    if len(rows) >= 2:
                        first_row_tds = [td.get_text(strip=True) for td in rows[1].find_all('td') if td.get_text(strip=True)]
                        if len(first_row_tds) >= 4:
                            first_snapshot['rqspf_win'] = first_row_tds[1]
                            first_snapshot['rqspf_draw'] = first_row_tds[2]
                            first_snapshot['rqspf_lose'] = first_row_tds[3]
                    
                    if len(rows) >= 3:
                        last_row_tds = [td.get_text(strip=True) for td in rows[-1].find_all('td') if td.get_text(strip=True)]
                        if len(last_row_tds) >= 4:
                            m['rqspf_win'] = last_row_tds[1]
                            m['rqspf_draw'] = last_row_tds[2]
                            m['rqspf_lose'] = last_row_tds[3]
                
                if first_snapshot:
                    m['_first_snapshot'] = first_snapshot
                if official_last_t:
                    m['_official_last_updated'] = official_last_t
                
            except Exception as e:
                print(f"  抓取 {m.get('match_id','')} 详情失败: {e}")
        
        driver.quit()
    
    def compare_and_merge(self, new_matches: List[Dict], existing_data: Dict, local_now: str) -> List[Dict]:
        if not new_matches:
            return []
        
        flat_out = []
        stats = {'new': 0, 'updated': 0, 'unchanged': 0}
        
        def gen_symbol_by_float_cmp(new_val: str, old_val: str) -> str:
            try:
                n = float(new_val)
                o = float(old_val)
                if abs(n - o) >= 0.001:
                    return '↑' if n > o else '↓'
            except:
                pass
            return '→'
        
        def pub_time(m, default):
            t = m.get('_official_last_updated', '')
            return t if t else ""
        
        for new_m in new_matches:
            match_id = str(new_m.get('match_id', ''))
            if not match_id:
                continue
            
            old_ver = existing_data.get(match_id, None)
            
            if new_m:
                first_snapshot = new_m.get('_first_snapshot', None)
                official_last_t = pub_time(new_m, local_now)
                official_first_t = ''
                
                if first_snapshot:
                    official_first_t = first_snapshot.get('first_seen', official_last_t)
                    first_val = {}
                    for k in ['spf_win', 'spf_draw', 'spf_lose', 'rqspf_win', 'rqspf_draw', 'rqspf_lose']:
                        first_val[k] = first_snapshot.get(k, "")
                elif old_ver and old_ver.get('first'):
                    first_row = old_ver['first']
                    official_first_t = first_row.get('first_seen', official_last_t)
                    first_val = {}
                    for k in ['spf_win', 'spf_draw', 'spf_lose', 'rqspf_win', 'rqspf_draw', 'rqspf_lose']:
                        first_val[k] = first_row.get(k, "")
                else:
                    first_val = {k: new_m.get(k, "") for k in ['spf_win', 'spf_draw', 'spf_lose', 'rqspf_win', 'rqspf_draw', 'rqspf_lose']}
                    official_first_t = official_last_t
                
                one_row = new_m.copy()
                one_row['first_seen'] = official_first_t
                one_row['last_updated'] = official_last_t
                for k in ['spf_win', 'spf_draw', 'spf_lose', 'rqspf_win', 'rqspf_draw', 'rqspf_lose']:
                    one_row[k + '_change'] = gen_symbol_by_float_cmp(
                        str(one_row.get(k, "")), str(first_val.get(k, ""))
                    )
                if old_ver:
                    stats['unchanged' if (old_ver.get('last') and str(old_ver['last'].get('last_updated','')) == official_last_t) else 'updated'] += 1
                else:
                    stats['new'] += 1
                    print(f"  [新比赛] {new_m.get('match_id','')} 官网最后更新: {official_last_t}")
                flat_out.append(one_row)
        
        print(f"\n📊 单行模式：新增={stats['new']}, 更新={stats['updated']}, 不变={stats['unchanged']}, 总行数={len(flat_out)}")
        return flat_out
    
    def save_to_csv(self, matches: List[Dict], filename: str = None):
        if not matches:
            print("FAIL 无数据可保存")
            return
        
        if filename is None:
            save_folder = self.get_save_folder()
            filename = os.path.join(save_folder, "实时数据更新.csv")
        
        df = pd.DataFrame(matches)
        columns_to_drop = ['weekday', 'match_no', '_mid', '_official_first_seen']
        for col in columns_to_drop:
            if col in df.columns:
                df = df.drop(columns=[col])
        
        if 'first_seen' in df.columns and 'last_updated' in df.columns:
            df['发布时间'] = df['last_updated']
            if 'first_seen' in df.columns:
                df = df.drop(columns=['first_seen'])
            if 'last_updated' in df.columns:
                df = df.drop(columns=['last_updated'])
        
        to_csv_header, _, csv_order = self.get_column_mappings()
        df = df.rename(columns=to_csv_header)
        
        final_columns = [c for c in csv_order if c in df.columns]
        df = df[final_columns]
        
        df.to_csv(filename, index=False, encoding='utf-8-sig')
        print(f"OK 数据已保存至：{filename} (总行数: {len(df)}, 单列合并时间)")
        
        xlsx_filename = filename.replace('.csv', '.xlsx')
        df.to_excel(xlsx_filename, index=False, engine='openpyxl')
        print(f"OK 数据已保存至：{xlsx_filename}")
        
        return filename
    
    def save_to_json(self, matches: List[Dict], filename: str = None):
        """保存数据到JSON文件（所有键使用中文，与CSV列名统一）"""
        if not matches:
            print("FAIL 无数据可保存")
            return
        
        if filename is None:
            save_folder = self.get_save_folder()
            filename = os.path.join(save_folder, "实时数据更新.json")
        
        to_csv_header, _, _ = self.get_column_mappings()
        
        cleaned_matches = []
        for m in matches:
            cleaned = m.copy()
            for f in ['weekday', 'match_no', '_mid', '_official_first_seen', '_official_last_updated']:
                cleaned.pop(f, None)
            for internal_key, csv_key in to_csv_header.items():
                if internal_key in cleaned:
                    cleaned[csv_key] = cleaned.pop(internal_key)
            cleaned_matches.append(cleaned)
        
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(cleaned_matches, f, ensure_ascii=False, indent=2)
        print(f"OK 数据已保存至：{filename}")
        return filename
    
    def print_matches(self, matches: List[Dict], limit: int = 10):
        if not matches:
            print("无比赛数据")
            return
        if not isinstance(matches[0], dict):
            print(f"  matches 元素不是 dict: type={type(matches[0])}")
            return
        
        print("\n" + "-"*120)
        print(f"{'编号':<8} {'赛事':<6} {'时间':<6} {'主队':<12} VS {'客队':<12} {'让球':<5} {'胜':<7} {'平':<7} {'负':<7}")
        print("-"*120)
        
        for i, match in enumerate(matches[:limit]):
            try:
                if not isinstance(match, dict):
                    print(f"  行{i}: 不是 dict = {match}")
                    continue
                _win = color_odds_by_symbol(str(match.get('spf_win','')), str(match.get('spf_win_change','')))
                print(f"{match.get('match_id','N/A'):<8} {match.get('league',''):<6} {match.get('time',''):<6} "
                      f"{str(match.get('home_team','')):<12} VS {str(match.get('away_team','')):<12} {str(match.get('handicap','')):<5}"
                      f"{_win:<18} ")
            except Exception as e:
                print(f"  行{i} print_matches KeyError: match.keys={list(match.keys())[:10]} e={type(e).__name__}:{e}")
        
        if len(matches) > limit:
            print(f"... 共 {len(matches)} 场比赛，显示前{limit}条")
        print("-"*120 + "\n")
    
    def run(self, output_format: str = "both", print_preview: bool = True, force_refetch_first_data: bool = False):
        print("="*60)
        print("开始获取竞彩足球实时数据...")
        print("="*60)
        
        html = self.get_html()
        if not html:
            print("FAIL 网页获取失败，程序退出")
            return None
        
        update_time = self.extract_update_time(html)
        if update_time:
            print(f"数据更新时间：{update_time}")
        
        new_matches = self.parse_matches(html)
        if not new_matches:
            print("FAIL 未能解析到比赛数据")
            return None
        
        print(f"\nINFO 抓取 {len(new_matches)} 场官网最后更新时间+赔率基值...")
        self.fetch_publish_times_for_matches(new_matches)
        
        if force_refetch_first_data:
            existing_data = {}
        else:
            existing_data = self.load_existing_data()
        
        local_now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        matches = self.compare_and_merge(new_matches, existing_data, local_now)
        
        if print_preview:
            self.print_matches(matches)
        
        if output_format in ['csv', 'both']:
            self.save_to_csv(matches)
        
        if output_format in ['json', 'both']:
            self.save_to_json(matches)
        
        print("="*60)
        print("任务完成")
        print("="*60)
        return matches

if __name__ == '__main__':
    import time
    import traceback
    
    print("=== 竞彩足球实时数据更新程序 ===")
    print(f"启动时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    last_run_date_file = r"d:\足球\_last_run_date.txt"
    today = datetime.now().strftime('%Y-%m-%d')
    
    force_refetch = False
    if os.path.exists(last_run_date_file):
        with open(last_run_date_file, 'r', encoding='utf-8') as f:
            last_date = f.read().strip()
        if last_date != today:
            force_refetch = True
            print(f"当日首次启动，将强制重新抓取所有比赛数据")
    else:
        force_refetch = True
        print(f"首次运行，将抓取所有比赛数据")
    
    with open(last_run_date_file, 'w', encoding='utf-8') as f:
        f.write(today)
    
    spider = LotterySpider()
    
    while datetime.now().hour < 23:
        try:
            spider.run(output_format='both', print_preview=True, force_refetch_first_data=force_refetch)
            force_refetch = False
            
            next_time = (datetime.now() + pd.Timedelta(minutes=15)).strftime('%m-%d %H:%M')
            print(f"\n[休眠15分钟] 下次抓取时间: {next_time}")
            
            count = 0
            while count < 15 and datetime.now().hour < 23:
                time.sleep(60)
                count += 1
                
        except Exception as e:
            print(f"运行出错: {e}")
            traceback.print_exc()
            print("等待60秒后重试...")
            time.sleep(60)
        
    print("[23点到达] 程序自动退出...")
