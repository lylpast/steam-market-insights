# Steam Market Insights

An end-to-end Steam game data collection, analysis, and visualization platform built on public Steam Store data. It continuously scrapes games into MySQL, runs multi-dimensional statistics with Pandas/NumPy, and presents the results through interactive ECharts visualizations served by a Flask web app.

This project is derived from [Xayanium/Steam-Data-Analysis](https://github.com/Xayanium/Steam-Data-Analysis) (the `feature/mysql-version` branch). The original version used "MySQL storage + MapReduce (mrjob) offline computation" with a one-shot / manually triggered crawler. This project keeps the overall architecture but reworks it: the MapReduce/HBase/Spark dependencies are removed and replaced by local, real-time Pandas computation; the crawler becomes a persistent background process that scrapes incrementally; and the frontend has been fully redesigned.

## 1. Tech Stack

| Layer | Technologies |
| --- | --- |
| Data collection | Selenium, Chrome DevTools Protocol (CDP), webdriver-manager |
| Data storage | MySQL (local instance, utf8mb4) |
| Data processing | Pandas, NumPy, Jieba word segmentation |
| Backend | Flask |
| Frontend | Bootstrap 4, ECharts, echarts-wordcloud, DataTables |

## 2. Architecture

```text
Steam Store (list pages / detail pages)
        |
        | Selenium + CDP continuous scraping
        v
MySQL (games table, user table)
        |
        | Pandas read & clean
        v
analyzer/deal_data.py (multi-dimensional statistics)
        |
        | atomic result write
        v
analyzer/SenrenBanka.json
        |
        | Flask reads
        v
ECharts visualization pages
```

The crawler is a persistent background process: once started it keeps running, walks through Steam game list pages, fills in detail data page by page, and continuously inserts into MySQL. After each list page is completed, the analysis is recomputed so the frontend data stays up to date.

Analysis results are written to an intermediate JSON file: they are first written to a temp file and then atomically replaced with `os.replace`, which prevents the frontend from reading a half-written file while the results update.

## 3. Database Schema

Data is stored in the local MySQL database `steam_data` (utf8mb4), with two tables.

```sql
USE steam_data;

CREATE TABLE `games` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `title` varchar(255) CHARACTER SET utf8mb4 DEFAULT NULL,
  `icon` varchar(512) DEFAULT NULL,
  `platform` json DEFAULT NULL,
  `release_date` varchar(100) DEFAULT NULL,
  `review_summary` text,
  `discount` int(11) DEFAULT NULL,
  `original_price` float DEFAULT NULL,
  `final_price` float DEFAULT NULL,
  `detail_link` varchar(512) DEFAULT NULL,
  `types` json DEFAULT NULL,
  `description` text,
  `developer` varchar(255) DEFAULT NULL,
  `publisher` varchar(255) DEFAULT NULL,
  `image_link` varchar(512) DEFAULT NULL,
  `video_link` varchar(512) DEFAULT NULL,
  `review` json DEFAULT NULL,
  `sys_requirements` json DEFAULT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

CREATE TABLE `user` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `username` varchar(255) NOT NULL,
  `password` varchar(255) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `username` (`username`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;
```

- `games`: the main game data table. `platform`, `types`, `review`, and `sys_requirements` are stored as JSON; `review_summary` stores the review-rating summary; `original_price` / `final_price` store the original and discounted price.
- `user`: platform login users, with a unique `username`.

## 4. Core Modules

### 4.1 Data collection (`spiders/`)

Drives Chrome with Selenium and scrapes Steam list and detail pages via CDP.

Collected fields: title, icon, supported platforms, release date, review summary, discount, original price, final price, detail link, type tags, description, developer, publisher, cover image, trailer, player reviews, and minimum / recommended system requirements.

It de-duplicates by title before inserting, resumes scraping for records whose detail data is empty, and uses random sleeps plus exponential-backoff retries to stay stable during long-running continuous execution.

After completing the detail data for each list page, it automatically invokes the analysis script to regenerate the results.

### 4.2 Data analysis (`analyzer/deal_data.py`)

Reads data from MySQL, performs the following statistics with Pandas/NumPy, and writes the results to `analyzer/SenrenBanka.json`:

| Task | Description |
| --- | --- |
| `years` | Game count by release year |
| `reviews` | Distribution of review ratings (e.g. "好评如潮" / Overwhelmingly Positive, "特别好评" / Very Positive) |
| `prices` | Game count by 10-unit price bin |
| `avg_review_by_price` | Average positive-review rate per price bin |
| `platforms` | Game count by platform (Windows / macOS / Linux, etc.) |
| `types` / `top_types` | Game count per type tag, and the top 20 types |
| `max_types` | The most common game type |
| `type_trends_by_year` | Yearly release trend of the top 20 types |
| `type_quadrant_data` | Average price, average review rate, and count per type |
| `good_vs_bad_analysis` | Grouped statistics for positive / negative / mixed review ratings |
| `max_prices` / `max_discounts` | Games with the highest price / highest discount in the database |
| `developer_analysis` | Game count and average review rate per developer |
| Publisher analysis | Average original price and average discount per publisher |
| `optimization_analysis` | Relationship between hardware requirements (e.g. RAM) and review rate |
| `nlp_wordcloud` | Top positive / negative keywords based on Jieba segmentation |
| `tag_correlation` | Review characteristics of high-frequency tag pairs |
| `Deal_Score` | Top value-for-money list combining discount, review rate, and review volume |
| `F2P_Score` | Top free-to-play games ranked by review score |

### 4.3 Web application (`app.py`, `utils/`)

Flask provides login / registration, data retrieval, and page rendering.

- `utils/query.py`: wraps MySQL operations with a connection pool.
- `utils/get_data.py`: fetches data from MySQL / the JSON analysis result for each page.

## 5. Page Features

### 5.1 Home (`/home`)

- Four KPI cards: hottest game type, highest price, biggest discount, supported platforms.
- Data snapshot carousel: four visualization snapshots covering price, type, year, and review.
- Three leaderboards: value-for-money recommendations, free-to-play recommendations, and popular game types, with gold / silver / bronze badges for the top three.

### 5.2 Data table (`/table`)

- Shows all game details (name, cover, description, types, current price, review, release date, platforms, developer / publisher) with DataTables.
- Supports keyword search, column sorting, and pagination.

### 5.3 Game search (`/search`)

- Searches games by name and shows cover, developer / publisher, price and discount tags, type tags, description, and release date.
- Provides a player-review carousel (prev / next) and minimum / recommended system requirements cards.

### 5.4 Price analysis (`/price`)

- Price-bin bar chart: game count per 10-unit price bin.
- Price vs. review-rate bar chart: average positive-review rate per price bin.
- Computed from `prices` and `avg_review_by_price` in `deal_data.py`, rendered as ECharts bar charts.

### 5.5 Type analysis (`/type`)

- Game type bar chart: game count per type tag.
- Type quadrant bubble chart: X = average price, Y = average review rate, bubble size = game count of that type.
- Rendered with ECharts bar + scatter charts.

### 5.6 Review analysis (`/review`)

- Review-rating pie chart: proportion of each rating.
- Positive / negative keyword charts built with Jieba segmentation and stop-word filtering.
- Rendered with ECharts pie + bar charts.

### 5.7 Year analysis (`/year`)

- Release-year bar chart: number of games released each year.
- Top-20 type yearly trend chart: how release counts of popular types change over the years.
- Rendered with ECharts bar + line charts.

### 5.8 Advanced insights (`/advanced`)

- Developer view: game-count bar chart + average-review-rate line (dual Y axis).
- Publisher view: average-original-price bar chart + average-discount line (dual Y axis).
- Optimization complaints: bar chart of hardware requirements and review rates.
- Word clouds: positive / negative review keywords (wordCloud).
- Tag correlation: positive / negative statistics of high-frequency tag pairs.

## 6. Running (local MySQL)

1. Update the MySQL connection info in `config.json`.
2. Create the `steam_data` database (utf8mb4) in MySQL and run the schema above.
3. Install dependencies: `flask`, `pymysql`, `selenium`, `webdriver-manager`, `pandas`, `numpy`, `jieba`.
4. Start: `python app.py`; the service runs at `http://127.0.0.1:5000`.

On startup, the app initializes the first analysis run and launches the continuous crawler in the background. Log in to browse the pages.

## Disclaimer

This project is for learning and research purposes only. All game data belongs to Steam / Valve.
