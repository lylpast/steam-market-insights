# Selenium：模拟用户操作浏览器
# WebDriverManager:自动下载并管理与你本地Chrome浏览器版本相匹配的chromedriver
import math
import os
import os.path
import re
import sys
import time
import json
import csv
import random
import subprocess
from pathlib import Path
from selenium import webdriver
from selenium.common import NoSuchElementException, TimeoutException, WebDriverException
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select

# 获取项目根目录的绝对路径
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

from utils.query import QueryData
query = QueryData()


class Spider(object):
    def __init__(self, id=None, spider_url=None, title=None):
        self.spider_url = spider_url
        self.title = title
        self.id = id
        self.root_path = Path(__file__).parent.parent.resolve()
        self.conf_path = os.path.join(self.root_path, 'config.json')
        self.driver = self.start_browser()

        self.type_list = None
        self.description = None
        self.developer = None
        self.publisher = None
        self.image_links = None
        self.spider_result_list = None

    def start_browser(self):
        option = webdriver.ChromeOptions()
        option.page_load_strategy = 'eager'
        option.add_argument("--disable-gpu")
        option.add_argument("--no-sandbox")
        option.add_argument("--no-zygote")
        option.add_argument("--window-size=1920,1080")
        # 如果需要在后台完全静默运行不弹窗，可以取消下面这行的注释：
        option.add_argument("--headless=new")

        option.add_experimental_option("prefs", {
            "profile.managed_default_content_settings.images": 2
        })
        option.add_argument("--disable-extensions")
        option.add_argument("--disable-popup-blocking")

        # 去自动化指纹
        option.add_argument("--disable-blink-features=AutomationControlled")
        option.add_experimental_option("excludeSwitches", ["enable-automation"])
        option.add_experimental_option("useAutomationExtension", False)

        user_agents = [
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
        ]
        option.add_argument(f"--user-agent={random.choice(user_agents)}")

        # 使用本机已缓存的 chromedriver，避免 ChromeDriverManager 联网检查版本时卡住
        driver_path = os.path.join(
            os.path.expanduser("~"),
            r".wdm\drivers\chromedriver\win64\159.0.8154.112\chromedriver-win32\chromedriver.exe",
        )
        if os.path.exists(driver_path):
            service = Service(driver_path)
        else:
            service = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=option)

        driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {
            "source": "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
        })

        driver.implicitly_wait(1)
        if self.spider_url:
            driver.get(self.spider_url)
        return driver

    def inject_steam_cookies(self):
        """注入免年龄验证 + 简体中文 Cookie"""
        try:
            self.driver.get("https://store.steampowered.com/about/")
            cookies = [
                {'name': 'birthtime', 'value': '631123201', 'path': '/'},
                {'name': 'lastagecheckage', 'value': '1-January-1990', 'path': '/'},
                {'name': 'wants_mature_content', 'value': '1', 'path': '/'},
                {'name': 'mature_content', 'value': '1', 'path': '/'},
                {'name': 'Steam_Language', 'value': 'schinese', 'path': '/'}
            ]
            for c in cookies:
                self.driver.add_cookie(c)
            print("已成功注入免年龄验证与中文环境 Cookie。")
        except Exception as e:
            print(f"注入 Cookie 失败 (不影响后续流程): {e}")

    def is_driver_alive(self):
        try:
            _ = self.driver.title
            return True
        except (WebDriverException, Exception):
            return False

    def save_to_database_single(self, row_data: list):
        """
        【去重入库】如果该游戏链接或标题已存在，则跳过插入，避免实时长跑时重复入库
        """
        try:
            exists = query.query_mysql(
                "SELECT id FROM games WHERE title = %s LIMIT 1",
                [row_data[0]], 'select'
            )
            if exists:
                print(f'游戏已存在，跳过列表入库: {row_data[0]}')
                return False

            query.query_mysql("""
                insert into games (
                    title, icon, platform, release_date, review_summary,
                    discount, original_price, final_price, detail_link
                )
                values(%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """, row_data, 'insert')
            print(f'数据库直存成功: {row_data[0]}')
            return True
        except Exception as e:
            print(f'数据库直存失败 ({row_data[0]}): {e}')
            return False

    def save_to_databases_detail(self):
        if not self.spider_result_list:
            return
        query.query_mysql("""
            update games
            set types=%s, description=%s, developer=%s, publisher=%s, image_link=%s, review=%s, sys_requirements=%s
            where id=%s
        """, self.spider_result_list, 'update')

    def spider_search_page(self) -> int:
        """
        爬取当前搜索页，返回抓取到的游戏数量（若为 0 代表已经到底或被限流）
        """
        print(f"开始爬取搜索页数据: {self.spider_url}")
        try:
            wait = WebDriverWait(self.driver, 15)
            game_list = wait.until(
                EC.presence_of_all_elements_located((By.XPATH, "//a[contains(@class, 'search_result_row')]"))
            )
        except TimeoutException:
            print(f"页面 {self.spider_url} 未找到任何游戏或已到达最后一页。")
            return 0

        print(f"本页抓取到的游戏数量：{len(game_list)}")
        for game in game_list:
            try:
                title = game.find_element(by=By.XPATH, value=".//span[@class='title']").text
                icon = game.find_element(by=By.XPATH, value=".//img").get_attribute('src')
                release_date = game.find_element(by=By.XPATH, value=".//div[contains(@class, 'search_released')]").text
                try:
                    review_summary = game.find_element(
                        by=By.XPATH,
                        value=".//span[contains(@class, 'search_review_summary')]"
                    ).get_attribute('data-tooltip-html').replace('<br>', ' ')
                except Exception:
                    review_summary = ''
                detail_link = game.get_attribute('href')
                platform_list = game.find_elements(by=By.XPATH, value="./div[2]//span[contains(@class, 'platform_img')]")
                _platform = []
                for x in platform_list:
                    cls = x.get_attribute('class')
                    if re.search('win', cls):
                        _platform.append("win")
                    elif re.search('mac', cls):
                        _platform.append("mac")
                    elif re.search('linux', cls):
                        _platform.append("linux")

                try:
                    final_price = re.search(
                        r"[\d.,]+",
                        game.find_element(by=By.XPATH, value=".//div[contains(@class, 'discount_final_price')]").text
                    ).group()
                except Exception:
                    final_price = 0

                try:
                    discount_text = game.find_element(by=By.XPATH, value=".//div[@class='discount_pct']").text
                    discount = 100 - int(re.search(r"\d+", discount_text).group())
                    original_price_text = game.find_element(
                        by=By.XPATH,
                        value=".//div[contains(@class, 'discount_original_price')]"
                    ).text
                    original_price = float(re.search(r"[\d.,]+", original_price_text).group())
                except Exception:
                    discount = 0
                    original_price = final_price

                self.save_to_database_single([
                    title,
                    icon,
                    json.dumps(_platform),
                    release_date,
                    review_summary,
                    discount,
                    original_price,
                    final_price,
                    detail_link
                ])
            except Exception as e:
                print(f"单条搜索结果解析跳过: {e}")
                continue

        return len(game_list)

    def scroll_to_reviews_safely(self):
        try:
            anchor_found = self.driver.execute_script("""
                var target = document.getElementById('app_reviews_hash') 
                          || document.getElementById('user_reviews_container')
                          || document.querySelector('.sysreq_contents');
                if (target) {
                    var rect = target.getBoundingClientRect();
                    var targetY = window.pageYOffset + rect.top;
                    window.scrollTo({top: targetY * 0.5, behavior: 'smooth'});
                    return targetY;
                }
                return 0;
            """)
            time.sleep(random.uniform(0.4, 0.7))

            if anchor_found and anchor_found > 0:
                self.driver.execute_script(f"window.scrollTo({{top: {anchor_found + 300}, behavior: 'smooth'}});")
            else:
                self.driver.execute_script("window.scrollTo({top: document.body.scrollHeight * 0.4, behavior: 'smooth'});")
                time.sleep(random.uniform(0.4, 0.6))
                self.driver.execute_script("window.scrollTo({top: document.body.scrollHeight * 0.75, behavior: 'smooth'});")

            time.sleep(random.uniform(0.6, 1.0))
        except Exception as e:
            print(f"  -> 滚动触发异常: {e}")

    def spider_detail_page(self):
        max_retry = 3
        retry_delay_base = 2
        for retry in range(max_retry):
            if not self.is_driver_alive():
                print(f"driver会话已断开，放弃 {self.title}")
                self.spider_result_list = None
                return
            try:
                wait = WebDriverWait(self.driver, 12)
                box = wait.until(EC.presence_of_element_located((By.XPATH, "//div[@class='glance_ctn']")))
                print(f"页面加载成功: {self.title}")
                break
            except TimeoutException:
                print(f"未找到常规内容，启动年龄验证兜底程序: {self.title}")
                try:
                    year_dropdown = WebDriverWait(self.driver, 5).until(EC.presence_of_element_located((By.ID, 'ageYear')))
                    Select(year_dropdown).select_by_value("1990")
                    self.driver.find_element(By.ID, 'view_product_page_btn').click()
                except Exception:
                    try:
                        view_page_button = WebDriverWait(self.driver, 5).until(
                            EC.element_to_be_clickable((By.ID, 'view_product_page_btn')))
                        view_page_button.click()
                    except Exception as e_simple:
                        print(f"无法通过验证，跳过此URL。错误: {e_simple}")
                        self.spider_result_list = None
                        return
                try:
                    box = WebDriverWait(self.driver, 12).until(
                        EC.presence_of_element_located((By.XPATH, "//div[@class='glance_ctn']"))
                    )
                    break
                except Exception as e_final:
                    print(f"年龄验证后加载失败，retry {retry+1}/{max_retry}, err: {e_final}")
                    time.sleep(retry_delay_base * (2 ** retry))
                    continue
            except WebDriverException as e_conn:
                print(f"连接被Steam断开ERR_CONNECTION_CLOSED，重试 {retry+1}/{max_retry}, {e_conn}")
                time.sleep(retry_delay_base * (2 ** retry))
                continue
        else:
            print(f"重试耗尽，页面 {self.title} 仍然无法加载")
            self.spider_result_list = None
            return

        # 提取基础信息
        type_list = [
            x.text for x in box.find_elements(by=By.XPATH, value=".//*[@class='glance_tags popular_tags']/a") if x.text
        ]
        try:
            description = box.find_element(by=By.XPATH, value=".//div[@class='game_description_snippet']").text
        except NoSuchElementException:
            description = 'No Review'

        developer_elements = box.find_elements(by=By.XPATH, value=".//div[@class='summary column']/a")
        developer = developer_elements[0].text if len(developer_elements) > 0 else ''
        publisher = developer_elements[1].text if len(developer_elements) > 1 else ''

        try:
            image_link = box.find_element(by=By.XPATH, value=".//img").get_attribute('src')
        except NoSuchElementException:
            image_link = ''

        try:
            box_sysreq = self.driver.find_element(by=By.XPATH, value="//div[@class='sysreq_contents']")
            lowest_req = [
                x.text
                for x in box_sysreq.find_elements(by=By.XPATH, value=".//div[@class='game_area_sys_req_leftCol']//li")
                if x.text
            ]
            if not len(lowest_req):
                lowest_req = [
                    x.text
                    for x in box_sysreq.find_elements(by=By.XPATH, value=".//div[@class='game_area_sys_req_full']//li")
                    if x.text
                ]
            suggest_req = [
                x.text
                for x in box_sysreq.find_elements(by=By.XPATH, value=".//div[@class='game_area_sys_req_rightCol']//li")
                if x.text
            ]
            sys_requirements = [lowest_req, suggest_req]
        except NoSuchElementException:
            sys_requirements = [[], []]

        # 抓取评论
        review_list = []
        try:
            self.scroll_to_reviews_safely()

            card_xpath = (
                "//div[@role='list']//div[@role='button' and contains(@class, 'Panel') and .//a[contains(@href, '/recommended/')]] | "
                "//div[contains(@class, 'amNoDX2pd1HfanrHX9QUo')] | "
                "//div[contains(@class, 'review_box')]"
            )

            WebDriverWait(self.driver, 6).until(
                EC.presence_of_element_located((By.XPATH, card_xpath))
            )

            review_items = self.driver.find_elements(By.XPATH, card_xpath)
            for item in review_items[:10]:
                try:
                    content_xpath = (
                        ".//div[contains(@class, '_3QloCWvWesFo3QI7yfd8sL')] | "
                        ".//div[contains(@class, 'uxZHwbCMxnLnMBo894hNi')]/div[1] | "
                        ".//hr/preceding-sibling::div[.//div][1]/div[1]/div[1] | "
                        ".//div[@class='content']"
                    )
                    content = item.find_element(By.XPATH, content_xpath).text.strip()
                    if not content:
                        continue

                    try:
                        vote_xpath = (
                            ".//div[contains(@class, '_17lxcLR8FnXBii5ZgrKZCf')] | "
                            ".//a[contains(@href, '/recommended/')]//div[text()='推荐' or text()='不推荐' or text()='Recommended' or text()='Not Recommended'] | "
                            ".//div[contains(@class, 'title')]"
                        )
                        vote_text = item.find_element(By.XPATH, vote_xpath).text.strip()
                    except NoSuchElementException:
                        vote_text = ""

                    try:
                        hour_xpath = (
                            ".//div[contains(@class, '_1N9XZTVu3iXgXmyuKwSF4E')] | "
                            ".//a[contains(@href, '/recommended/')]//div[contains(text(), '小时') or contains(text(), 'hrs')] | "
                            ".//div[contains(@class, 'hours')]"
                        )
                        hour_text = item.find_element(By.XPATH, hour_xpath).text.strip()
                    except NoSuchElementException:
                        hour_text = ""

                    formatted_review = f"{vote_text}：{content}。\n{hour_text}"
                    review_list.append(formatted_review)
                except Exception:
                    continue

            print(f"  -> 成功爬取到 {len(review_list)} 条评论。")
        except TimeoutException:
            print(f"  -> 页面无评论或评论区未加载出卡片: {self.title}")
        except Exception as e:
            print(f"  -> 评论抓取异常: {e}")

        self.spider_result_list = [
            json.dumps(type_list, ensure_ascii=False),
            description,
            developer,
            publisher,
            image_link,
            json.dumps(review_list, ensure_ascii=False),
            json.dumps(sys_requirements, ensure_ascii=False),
            self.id
        ]


def trigger_data_analysis():
    """
    每爬完一页后，立即调用 deal_data.py 更新 SenrenBanka.json
    """
    root_dir = Path(__file__).parent.parent.resolve()
    deal_data_script = root_dir / 'analyzer' / 'deal_data.py'
    if not deal_data_script.exists():
        # 兼容在同一目录下的情况
        deal_data_script = Path(__file__).parent / 'deal_data.py'

    if deal_data_script.exists():
        print(f"\n>>> [实时更新] 正在运行数据分析引擎 ({deal_data_script.name})...")
        res = subprocess.run([sys.executable, str(deal_data_script)], capture_output=True)
        out = res.stdout.decode('utf-8', errors='ignore').strip()
        err = res.stderr.decode('utf-8', errors='ignore').strip()
        print(f">>> [实时更新] 分析完成！耗时: {out} 秒")
        if err:
            print(f">>> [分析日志]: {err}")
    else:
        print(f">>> [警告] 未找到分析脚本: {deal_data_script}")


if __name__ == '__main__':
    st_time = time.time()
    # 复用同一个浏览器实例，先注入 Cookie
    browser = Spider(id=None, spider_url='https://store.steampowered.com', title=None)
    browser.inject_steam_cookies()

    page_num = 1
    MAX_PAGE = 500  # 安全上限，如果页面没游戏了会自动提前 break

    try:
        while page_num <= MAX_PAGE:
            print(f"\n==========================================")
            print(f"   开始执行第 {page_num} 页 [列表 + 详情 + 分析] 闭环")
            print(f"==========================================")

            # 1. 爬取当前第 page_num 页的搜索列表
            target_url = f'https://store.steampowered.com/search/?page={page_num}&ndl=1'
            browser.spider_url = target_url
            browser.driver.get(target_url)
            count = browser.spider_search_page()

            if count == 0:
                print(f"第 {page_num} 页未获取到任何游戏，已到达末页，爬虫结束！")
                break

            # 2. 立即查询数据库中尚未爬取详情页的游戏（即刚插入的这一页游戏）
            elements = query.query_mysql(
                "select id, detail_link, title from games where types is null order by id desc",
                [], 'select'
            )

            if elements:
                print(f"--- 第 {page_num} 页共有 {len(elements)} 个待爬详情页任务 ---")
                for idx, item in enumerate(elements, 1):
                    game_id, game_url, game_title = item
                    print(f"\n[第{page_num}页 - 详情 {idx}/{len(elements)}] 正在处理: {game_title}")
                    try:
                        # 如果浏览器意外断开，自动重启实例
                        if not browser.is_driver_alive():
                            print("检测到浏览器会话断开，正在重启浏览器...")
                            try:
                                browser.driver.quit()
                            except Exception:
                                pass
                            browser = Spider(id=None, spider_url='https://store.steampowered.com', title=None)
                            browser.inject_steam_cookies()

                        browser.spider_url = game_url
                        browser.title = game_title
                        browser.id = game_id
                        browser.driver.get(game_url)
                        browser.spider_detail_page()

                        if browser.spider_result_list:
                            browser.save_to_databases_detail()
                            print(f"【成功保存详情】{game_title}")
                        else:
                            print(f"【详情爬取失败跳过】{game_title}")

                        # 防风控随机休眠
                        if idx % 15 == 0:
                            rest_time = random.uniform(8.0, 12.0)
                            print(f"--- 已连续爬取 {idx} 个，小憩 {rest_time:.1f} 秒防风控 ---")
                            time.sleep(rest_time)
                        else:
                            time.sleep(random.uniform(2.0, 4.0))

                    except Exception as e:
                        print(f"详情任务异常 ({game_title}): {e}")
                        continue

            # 3. 本页列表和详情全部爬完后，立即触发数据分析，更新 JSON！
            trigger_data_analysis()

            # 4. 准备进入下一页
            page_num += 1
            time.sleep(random.uniform(3.0, 5.0))

    finally:
        if browser and browser.driver:
            browser.driver.quit()
        print(f"全部任务结束，总运行时间: {time.time() - st_time:.2f}秒")