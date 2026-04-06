# シラバス・時間割取得スクリプト

時間割とシラバスを加工してjsonに変換するためのスクリプトです。
2024年からシラバスがPDFをやめてwebサイトになったので、最新バージョンのスクリプトの使い方を記載します。
2023年までのスクリプトの説明は[こちら](docs/2023.md)。

## 環境構築

```bash
$ docker-compose build
```

## 処理の流れ

1. **PDF → Excel 変換** — 大学配布の時間割PDF（学部用・留学生用）をExcelに変換
2. **シラバス取得** — 大学Webサイトからシラバス情報をスクレイピングしてJSONに出力
3. **時間割マージ** — シラバスJSONと時間割Excelを時間割コードで結合し、曜日・時限・教室付きのJSONを出力

## 設定ファイル

`app/config.yml` で全体の設定を行います。初回実行時に `config.yml.example` からコピーされます。

### 年度

```yml
year: 2026
```

### 時間割

```yml
timetable:
  import_path: "files/2026_timetable.xlsx"  # 入力Excel
  export_path: "files/2026_timetable.json"  # 出力JSON
  skip_rows: 1                               # Excelのヘッダー行数
```

### シラバス

スクレイピング対象の科目群ページURLを `urls` に指定します。

```yml
syllabus:
  urls:
    - "https://www2.okiu.ac.jp/syllabus/2026/8002_.html"
    - "https://www2.okiu.ac.jp/syllabus/2026/8004_.html"
  export_path: "files/2026_syllabus.json"
```

### PDF変換（任意）

2025年度以降、大学からExcel形式での時間割配布がなくなったため、PDFから変換します。
`input_pdfs` にPDFのパスを指定すると、`app.py` 実行時に自動でExcelに変換されます。

```yml
pdf_conversion:
  input_pdfs:
    - "../1st_faculty.pdf"
    - "../20250919_2nd_faculty.pdf"
    - "../1st_international_student.pdf"
    - "../20250919_2nd_international_student.pdf"
  output_xlsx: "files/2026_timetable.xlsx"
```

PDF変換のみを単独で実行する場合:

```bash
$ cd app
$ python convert_pdf_to_xlsx.py files/2026_timetable.xlsx ../1st_faculty.pdf ../20250919_2nd_faculty.pdf
```

学部用PDF（リスト形式）と留学生用PDF（グリッド形式）の両方に対応しています。

## 実行

```bash
$ docker-compose up
```

## 出力

実行すると以下のファイルが生成されます:

- `app/files/{year}_syllabus.json` — シラバスデータ
- `app/files/{year}_timetable.json` — 時間割+シラバス マージ済みデータ

## キャッシュについて

繰り返し大学ページにアクセスして負荷をかけないようにするため、`app/.cache` にキャッシュを保存しています。
初回のみDLするようにしているため、もし情報が古かったり問題が起きた場合等はディレクトリの中身を一度消してみてください。
