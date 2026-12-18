"""
需要处理的数据 (Pandas Refactor) - 终极完整版
包含所有原始图表数据 + A(厂商图鉴)、B(配置杀手)、C(NLP评论挖掘优化版)、D(标签降维打击)
支持原子写入，配合后台实时爬虫无缝更新前端数据
"""
import json
import time
import sys
import ast
from pathlib import Path
import pandas as pd
import re
import numpy as np
import pymysql
import os
from itertools import combinations
from collections import Counter

try:
    import jieba
    HAS_JIEBA = True
except ImportError:
    HAS_JIEBA = False
    print("提示: 未安装 'jieba' 库，评论 NLP 分析(功能C)将被跳过。可执行 pip install jieba 安装。", file=sys.stderr)


def get_data_from_db():
    config_path = Path(__file__).parent.parent.resolve()
    config_file = os.path.join(config_path, 'config.json')

    try:
        with open(config_file, 'rt', encoding='utf-8') as f:
            config = json.load(f)['mysql']
    except Exception as e:
        print(f"读取数据库配置失败: {e}", file=sys.stderr)
        sys.exit(1)

    connection = pymysql.connect(cursorclass=pymysql.cursors.DictCursor, **config)
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT * FROM games")
            rows = cursor.fetchall()
            df = pd.DataFrame(rows)
            return df
    except Exception as e:
        print(f"从数据库读取数据失败: {e}", file=sys.stderr)
        sys.exit(1)
    finally:
        connection.close()


def safe_literal_eval(data):
    if pd.isna(data):
        return []
    try:
        return ast.literal_eval(str(data))
    except (ValueError, SyntaxError, TypeError):
        return []


def handle_percent(text):
    if pd.isna(text): return None
    match = re.search(r'(\d+)%', str(text).strip())
    return float(match.group(1)) / 100 if match else None


def handle_count(text):
    if pd.isna(text): return None
    match = re.search(r'(\d+(?:,\d+)*)\s*篇用户评测', str(text).strip())
    return int(match.group(1).replace(',', '')) if match else None


def extract_ram_gb(req_str):
    """提取系统配置中的最低内存要求(GB)"""
    if pd.isna(req_str): return 0
    try:
        reqs = ast.literal_eval(req_str)
        if not reqs or len(reqs) == 0: return 0
        text = " ".join(reqs[0])
        match = re.search(r'(?:内存|Memory)[\s:：]*(\d+)\s*(?:GB|MB)', text, re.IGNORECASE)
        if not match:
            match = re.search(r'(\d+)\s*(?:GB|MB)\s*RAM', text, re.IGNORECASE)
        if match:
            val = int(match.group(1))
            if 'MB' in match.group(0).upper() or val > 256:
                val = val // 1024
            return val
    except:
        pass
    return 0


def analyze_data(df):
    result_json = {}
    if df.empty:
        return {
            'years': {}, 'reviews': {}, 'prices': {}, 'avg_review_by_price': {},
            'platforms': {}, 'types': {}, 'top_types': {}, 'max_types': {},
            'type_trends_by_year': {}, 'type_quadrant_data': [],
            'good_vs_bad_analysis': {}, 'max_prices': {}, 'max_discounts': {},
            'developer_analysis': {}, 'optimization_analysis': {},
            'nlp_wordcloud': {}, 'tag_correlation': {},
            'Deal_Score': {}, 'F2P_Score': {}
        }

    # ==========================
    # 0. 全局数据清洗
    # ==========================
    df['review_percent'] = df['review_summary'].apply(handle_percent)
    df['review_count'] = df['review_summary'].apply(handle_count)
    df['price_numeric'] = pd.to_numeric(df['final_price'], errors='coerce').fillna(0)
    df['discount_numeric'] = pd.to_numeric(df['discount'], errors='coerce').fillna(0)
    df['original_numeric'] = pd.to_numeric(df['original_price'], errors='coerce').fillna(0)
    df['types_list'] = df['types'].apply(safe_literal_eval)

    # ==========================
    # 1. 发售年份统计 (原功能)
    # ==========================
    try:
        df_year = df.copy()
        df_year['year'] = pd.to_numeric(df_year['release_date'].astype(str).str.split(' ').str[0], errors='coerce')
        df_year = df_year.dropna(subset=['year'])
        df_year['year'] = df_year['year'].astype(int)
        years_series = df_year.groupby('year').size()
        result_json['years'] = {str(key): value for key, value in years_series.to_dict().items()}
    except Exception as e:
        result_json['years'] = {}

    # ==========================
    # 2. 评测等级分布 (原功能)
    # ==========================
    try:
        df_review = df.copy()
        df_review['review_head'] = df_review['review_summary'].astype(str).str.split(' ').str[0]
        df_review = df_review[(df_review['review_head'].notna()) & (df_review['review_head'] != '') & (df_review['review_head'] != 'nan')]
        review_series = df_review.groupby('review_head').size()
        result_json['reviews'] = review_series.to_dict()
    except Exception as e:
        result_json['reviews'] = {}

    # ==========================
    # 3. 价格分箱区间 (原功能)
    # ==========================
    try:
        bins = (df['price_numeric'] // 10).astype(int) * 10
        bin_labels = bins.apply(lambda p: f'({p}, {p + 9})')
        price_series = bin_labels.value_counts()
        prices_list = sorted(price_series.to_dict().items(), key=lambda x: (len(x[0]), x[0]))
        result_json['prices'] = dict(prices_list)

        # 3.5 Price vs Review Analysis
        df_pr = df.dropna(subset=['review_percent']).copy()
        df_pr['price_bin'] = (df_pr['price_numeric'] // 10).astype(int) * 10
        df_pr['price_bin'] = df_pr['price_bin'].apply(lambda p: f'({p}, {p + 9})')
        avg_review_by_price = df_pr.groupby('price_bin')['review_percent'].mean()
        bin_order = [item[0] for item in prices_list]
        avg_review_by_price = avg_review_by_price.reindex(bin_order).dropna()
        result_json['avg_review_by_price'] = (avg_review_by_price * 100).round(2).to_dict()
    except Exception as e:
        result_json['prices'] = {}
        result_json['avg_review_by_price'] = {}

    # ==========================
    # 4. 平台支持统计 (原功能)
    # ==========================
    try:
        df_platform = df.copy()
        df_platform['platform_list'] = df_platform['platform'].apply(safe_literal_eval)
        platform_series = df_platform.explode('platform_list').groupby('platform_list').size()
        result_json['platforms'] = platform_series.to_dict()
    except Exception as e:
        result_json['platforms'] = {}

    # ==========================
    # 5. 游戏标签与类型 (原功能)
    # ==========================
    try:
        df_types_exploded = df.explode('types_list').dropna(subset=['types_list'])
        types_dict = df_types_exploded.groupby('types_list').size().to_dict()
        types_list = sorted(types_dict.items(), key=lambda x: x[1], reverse=True)
        top_types_list = [t[0] for t in types_list[:20]]

        result_json['types'] = types_dict
        result_json['top_types'] = dict(types_list[:20])
        result_json['max_types'] = {types_list[0][0]: types_list[0][1]} if types_list else {}

        # 5.5 Year vs Type Trends
        df_year_type = pd.merge(df_year[['id', 'year']], df_types_exploded[['id', 'types_list']], on='id', how='inner')
        df_top_year_type = df_year_type[df_year_type['types_list'].isin(top_types_list)]
        trends_data = df_top_year_type.groupby(['year', 'types_list']).size().unstack(fill_value=0)

        if not trends_data.empty:
            echarts_trends = {
                'years': list(trends_data.index.astype(str)),
                'legend': list(trends_data.columns),
                'series': [{'name': col, 'type': 'line', 'stack': 'Total', 'areaStyle': {}, 'data': list(trends_data[col])} for col in trends_data.columns]
            }
            result_json['type_trends_by_year'] = echarts_trends
        else:
            result_json['type_trends_by_year'] = {}

        # 5.6 Type Quadrant (Cost vs. Quality)
        df_quadrant_exploded = df.explode('types_list').dropna(subset=['review_percent', 'types_list'])
        agg_df = df_quadrant_exploded.groupby('types_list').agg(
            avg_review=('review_percent', 'mean'),
            avg_price=('price_numeric', 'mean'),
            count=('id', 'size')
        )
        agg_df_top20 = agg_df.loc[agg_df.index.isin(top_types_list)].reset_index()
        result_json['type_quadrant_data'] = [
            [round(row['avg_price'], 2), round(row['avg_review'] * 100, 2), row['count'], row['types_list']]
            for _, row in agg_df_top20.iterrows()
        ]
    except Exception as e:
        result_json['types'], result_json['top_types'], result_json['type_trends_by_year'], result_json['type_quadrant_data'] = {}, {}, {}, []

    # ==========================
    # 5.7 好坏游戏分析 (原功能)
    # ==========================
    try:
        def get_top_stats(sub_df):
            sub_exploded = sub_df.explode('types_list')
            top_types = sub_exploded['types_list'].value_counts().head(5).to_dict()
            avg_price = sub_df['price_numeric'].mean()
            return top_types, avg_price if pd.notna(avg_price) else 0

        rs = df['review_summary']
        result_json['good_vs_bad_analysis'] = {
            'good_games': {'top_types': get_top_stats(df[rs.str.startswith('好评如潮', na=False)])[0], 'avg_price': round(get_top_stats(df[rs.str.startswith('好评如潮', na=False)])[1], 2)},
            'bad_games': {'top_types': get_top_stats(df[rs.str.startswith('差评如潮', na=False)])[0], 'avg_price': round(get_top_stats(df[rs.str.startswith('差评如潮', na=False)])[1], 2)},
            'good_little_games': {'top_types': get_top_stats(df[rs.str.startswith('特别好评', na=False)])[0], 'avg_price': round(get_top_stats(df[rs.str.startswith('特别好评', na=False)])[1], 2)},
            'bad_little_games': {'top_types': get_top_stats(df[rs.str.startswith('特别差评', na=False)])[0], 'avg_price': round(get_top_stats(df[rs.str.startswith('特别差评', na=False)])[1], 2)},
            'mostly_good_games': {'top_types': get_top_stats(df[rs.str.startswith('多半好评', na=False)])[0], 'avg_price': round(get_top_stats(df[rs.str.startswith('多半好评', na=False)])[1], 2)},
            'mostly_bad_games': {'top_types': get_top_stats(df[rs.str.startswith('多半差评', na=False)])[0], 'avg_price': round(get_top_stats(df[rs.str.startswith('多半差评', na=False)])[1], 2)},
            'good_normal_games': {'top_types': get_top_stats(df[rs.str.startswith('好评', na=False)])[0], 'avg_price': round(get_top_stats(df[rs.str.startswith('好评', na=False)])[1], 2)},
            'bad_normal_games': {'top_types': get_top_stats(df[rs.str.startswith('差评', na=False)])[0], 'avg_price': round(get_top_stats(df[rs.str.startswith('差评', na=False)])[1], 2)},
            'mixed_games': {'top_types': get_top_stats(df[rs.str.startswith('褒贬不一', na=False)])[0], 'avg_price': round(get_top_stats(df[rs.str.startswith('褒贬不一', na=False)])[1], 2)}
        }
    except Exception as e:
        result_json['good_vs_bad_analysis'] = {}

    # ==========================
    # 6 & 7. 极值计算 (原功能)
    # ==========================
    try:
        max_p = df['price_numeric'].max()
        result_json['max_prices'] = {r['title']: r['price_numeric'] for _, r in df[df['price_numeric'] == max_p].iterrows()} if pd.notna(max_p) else {}

        max_d = df['discount_numeric'].max()
        result_json['max_discounts'] = {r['title']: int(r['discount_numeric']) for _, r in df[df['discount_numeric'] == max_d].iterrows()} if pd.notna(max_d) else {}
    except Exception as e:
        result_json['max_prices'], result_json['max_discounts'] = {}, {}

    # ==========================
    # 【新增 A】: 开发者与发行商图鉴
    # ==========================
    try:
        df_dev = df.dropna(subset=['developer', 'review_percent'])
        df_dev = df_dev[(df_dev['developer'] != '') & (df_dev['developer'] != 'None')]
        dev_stats = df_dev.groupby('developer').agg(count=('id', 'size'), avg_review=('review_percent', 'mean'))
        dev_top20 = dev_stats.sort_values(by='count', ascending=False).head(20)

        df_pub = df.dropna(subset=['publisher', 'original_numeric', 'discount_numeric'])
        df_pub = df_pub[(df_pub['publisher'] != '') & (df_pub['publisher'] != 'None')]
        pub_stats = df_pub.groupby('publisher').agg(count=('id', 'size'), avg_origin_price=('original_numeric', 'mean'), avg_discount=('discount_numeric', 'mean'))
        pub_conscience = pub_stats[pub_stats['count'] >= 3].sort_values(by='avg_discount', ascending=False).head(20)

        result_json['developer_analysis'] = {
            'top_producers': {dev: {'count': int(row['count']), 'avg_review': round(row['avg_review']*100, 2)} for dev, row in dev_top20.iterrows()},
            'publisher_conscience': {pub: {'avg_origin_price': round(row['avg_origin_price'], 2), 'avg_discount': round(row['avg_discount'], 2)} for pub, row in pub_conscience.iterrows()}
        }
    except Exception as e:
        result_json['developer_analysis'] = {}

    # ==========================
    # 【新增 B】: 硬件配置杀手榜
    # ==========================
    try:
        df['ram_req'] = df['sys_requirements'].apply(extract_ram_gb)
        hardware_killers = df[df['ram_req'] > 0].sort_values(by='ram_req', ascending=False).head(20)
        disasters = df[(df['ram_req'] >= 16) & (df['review_percent'] > 0) & (df['review_percent'] < 0.60)]
        disasters = disasters.sort_values(by='review_percent', ascending=True).head(20)

        result_json['optimization_analysis'] = {
            'hardware_killers': {row['title']: int(row['ram_req']) for _, row in hardware_killers.iterrows()},
            'optimization_disasters': {row['title']: {'ram': int(row['ram_req']), 'review': round(row['review_percent']*100, 2)} for _, row in disasters.iterrows()}
        }
    except Exception as e:
        result_json['optimization_analysis'] = {}

    # ==========================
    # 【新增 C】: NLP 评论挖掘
    # ==========================
    if HAS_JIEBA:
        try:
            stopwords = set([
                '的', '了', '是', '我', '们', '虽', '然', '在', '就', '这', '都', '玩', '你', '，', '。', '！', '？', '、',
                '也', '有', '和', '不', '人', '被', '啊', '但是', '还', '给', '没', '个', '到', '说', '吧', '去', '能',
                '会', '虽然', '即使', '然而', '已经', '非常', '如果', '等等', '时候', '可能', '直接', '不过', '完全', '一点',
                '怎么', '然后', '一样', '没有', '这种', '觉得', '为了', '之后', '这么', 'n10', '开始', 'the', '根本', '不能', '比较', '最后', '一些', '有点'
            ])

            def extract_top_keywords(df_subset):
                all_text = ""
                for review_str in df_subset['review'].dropna():
                    try:
                        reviews_arr = json.loads(review_str)
                        raw_text = " ".join(reviews_arr)
                        raw_text = re.sub(r'\d+\.?\d*\s*小时(游戏时间记录)?', '', raw_text)
                        raw_text = re.sub(r'(推荐|不推荐|评测|时间|记录|玩家|游戏|一个|这个|什么|还是|就是|自己|可以|不是|因为|真的|知道|体验|感觉|需要|现在|还有)', '', raw_text)
                        all_text += raw_text + " "
                    except: pass

                words = jieba.lcut(all_text)
                valid_words = [w for w in words if len(w) > 1 and w not in stopwords and not w.isnumeric()]
                return dict(Counter(valid_words).most_common(30))

            df_over_pos = df[df['review_summary'].str.contains('好评如潮|特别好评', na=False)]
            df_over_neg = df[df['review_summary'].str.contains('差评如潮|特别差评|多半差评', na=False)]

            result_json['nlp_wordcloud'] = {
                'positive_keywords': extract_top_keywords(df_over_pos.head(300)),
                'negative_keywords': extract_top_keywords(df_over_neg.head(300))
            }
        except Exception as e:
            result_json['nlp_wordcloud'] = {}

    # ==========================
    # 【新增 D】: 标签降维打击分析
    # ==========================
    try:
        def get_tag_pairs(tags_list):
            if not isinstance(tags_list, list) or len(tags_list) < 2: return []
            return [f"{p[0]} + {p[1]}" for p in combinations(sorted(tags_list), 2)]

        df_pairs = df.dropna(subset=['types_list', 'review_percent']).copy()
        df_pairs['tag_pairs'] = df_pairs['types_list'].apply(get_tag_pairs)
        df_exploded_pairs = df_pairs.explode('tag_pairs').dropna(subset=['tag_pairs'])

        pair_stats = df_exploded_pairs.groupby('tag_pairs').agg(count=('id', 'size'), avg_review=('review_percent', 'mean'))
        valid_pairs = pair_stats[pair_stats['count'] >= 10]

        wealth_codes = valid_pairs.sort_values(by=['avg_review', 'count'], ascending=[False, False]).head(20)
        poison_tags = valid_pairs.sort_values(by=['avg_review', 'count'], ascending=[True, False]).head(20)

        result_json['tag_correlation'] = {
            'wealth_codes': {tag: round(row['avg_review']*100, 2) for tag, row in wealth_codes.iterrows()},
            'poison_tags': {tag: round(row['avg_review']*100, 2) for tag, row in poison_tags.iterrows()}
        }
    except Exception as e:
        result_json['tag_correlation'] = {}

    # ==========================
    # 8. 评分榜单 (原功能)
    # ==========================
    try:
        df['Deal_Score'] = np.where(
            (df['price_numeric'] > 0) & (df['discount_numeric'] > 0),
            (((100 - df['discount_numeric']) / 100) * df['review_percent'] * np.log(df['review_count'] + 1)) / np.log(df['price_numeric'] + 1 + 1e-8),
            0
        )
        top_deals = df.sort_values(by='Deal_Score', ascending=False).head(20)
        result_json['Deal_Score'] = {row['title']: row['Deal_Score'] for _, row in top_deals.iterrows()}

        df['F2P_Score'] = np.where(df['price_numeric'] == 0, df['review_percent'] * np.log(df['review_count'] + 1), 0)
        top_f2p = df.sort_values(by='F2P_Score', ascending=False).head(20)
        result_json['F2P_Score'] = {row['title']: row['F2P_Score'] for _, row in top_f2p.iterrows()}
    except Exception as e:
        result_json['Deal_Score'], result_json['F2P_Score'] = {}, {}

    return result_json


if __name__ == '__main__':
    st = time.time()
    try:
        main_df = get_data_from_db()
        result_json_output = analyze_data(main_df)
    except Exception as e:
        print(f"处理数据时发生未知错误: {e}", file=sys.stderr)
        sys.exit(1)

    current_dir = Path(__file__).parent
    output_path = current_dir / 'SenrenBanka.json'
    temp_path = current_dir / 'SenrenBanka.json.tmp'
    try:
        # 先写临时文件，写完后原子替换正式文件，防止前端读取时文件写一半报错
        with open(temp_path, 'w', encoding='utf-8') as f:
            f.write(json.dumps(result_json_output, ensure_ascii=False, indent=4))
        os.replace(temp_path, output_path)
    except Exception as e:
        print(f"写入JSON文件时出错: {e}", file=sys.stderr)
        sys.exit(1)

    print(round(time.time() - st, 3))