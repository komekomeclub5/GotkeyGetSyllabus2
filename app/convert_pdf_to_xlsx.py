#!/usr/bin/env python3
"""PDF時間割表をExcelファイルに変換するスクリプト

Usage:
    python convert_pdf_to_xlsx.py <output_xlsx> <input_pdf> [<input_pdf2> ...]

Example:
    python convert_pdf_to_xlsx.py files/2026_timetable.xlsx ../1st_faculty.pdf ../2nd_faculty.pdf
"""

import pdfplumber
import openpyxl
import re
import sys


DAYS = ['月', '火', '水', '木', '金', '土', '日']

# 教室として認識するパターン (データ行内)
CLASSROOM_RE = re.compile(
    r'(\d+-\d+|体育館\S*|トレーニング\S*|図書館\S*|運動場\S*|'
    r'多目的\S*|模擬\S*|情報\d+\S*|教室不要)'
)

# 教室だけの行を検出するパターン
CLASSROOM_LINE_RE = re.compile(
    r'^(体育館\S*|トレーニング\S*|図書館\S*|運動場\S*|多目的\S*|模擬\S*),?$'
)

# データ行の先頭パターン
DATA_PREFIX_RE = re.compile(r'^(前期|後期|通年|集中)\s+([A-Za-z0-9]{10})\s+(.+)')


def clean_line(line):
    """時間表記などの不要な先頭部分を除去する"""
    line = re.sub(r'^\(\d{2}:\d{2}\s*', '', line)
    line = re.sub(r'^～\s*', '', line)
    line = re.sub(r'^\d{2}:\d{2}\)\s*', '', line)
    return line.strip()


def is_data_line(line):
    """学年除去後にデータ行かどうか判定"""
    clean = re.sub(r'^(\d)\s+', '', line)
    return bool(DATA_PREFIX_RE.match(clean))


def parse_page(page):
    """1ページからデータ行を抽出する"""
    text = page.extract_text()
    if not text:
        return []

    lines = text.split('\n')
    records = []

    # 曜日を抽出
    day = None
    for line in lines[:5]:
        m = re.match(r'^曜日\s+([月火水木金土日])', line)
        if m:
            day = m.group(1)
            break
    if not day:
        return []

    # 全行をクリーニングし、時限・タイプを付与
    entries = []
    current_period = None

    for line in lines:
        # 時限の検出
        period_match = re.match(r'^(\d)時限', line)
        if period_match:
            current_period = int(period_match.group(1))
            line = re.sub(r'^\d時限\s*', '', line)

        line = clean_line(line)
        if not line or not current_period:
            continue

        is_cls = bool(CLASSROOM_LINE_RE.match(line))
        is_dat = is_data_line(line) if not is_cls else False

        entries.append({
            'line': line,
            'period': current_period,
            'is_data': is_dat,
            'is_classroom': is_cls,
        })

    # データ行をパース。教室がない場合は前後の教室行から取得
    for i, entry in enumerate(entries):
        if not entry['is_data']:
            continue

        line = entry['line']
        period = entry['period']

        # 行内に教室があるか確認
        clean = re.sub(r'^(\d)\s+', '', line)
        m = DATA_PREFIX_RE.match(clean)
        if not m:
            continue

        rest = m.group(3)
        has_inline_classroom = bool(CLASSROOM_RE.search(rest))

        # 教室がない場合、隣接する教室行から取得
        ext_classroom = None
        if not has_inline_classroom:
            classrooms = []
            # 前方の教室行を収集
            j = i - 1
            while j >= 0 and entries[j]['is_classroom']:
                classrooms.insert(0, entries[j]['line'].rstrip(','))
                j -= 1
            # 後方の教室行を収集
            j = i + 1
            while j < len(entries) and entries[j]['is_classroom']:
                classrooms.append(entries[j]['line'].rstrip(','))
                j += 1
            if classrooms:
                ext_classroom = '、'.join(classrooms)

        record = parse_data_line(line, day, period, ext_classroom)
        if record:
            records.append(record)

    return records


def parse_data_line(line, day, period, ext_classroom=None):
    """1行のデータをパースしてレコードを返す"""
    # 学年の除去
    line = re.sub(r'^(\d)\s+', '', line)

    m = DATA_PREFIX_RE.match(line)
    if not m:
        return None

    semester = m.group(1)
    course_code = m.group(2)
    rest = m.group(3)

    if ext_classroom:
        # 外部教室あり: rest は "科目名 教員名 定員" の形式
        # 末尾の定員(数字)を除去
        rest_stripped = re.sub(r'\s+\d+$', '', rest).strip()
        course_title, instructor = split_course_and_instructor(rest_stripped)
        classroom = ext_classroom
    else:
        # 行内に教室あり: rest は "科目名 教員名 教室 定員" の形式
        classroom_match = None
        for cm in CLASSROOM_RE.finditer(rest):
            classroom_match = cm

        if not classroom_match:
            return None

        classroom = classroom_match.group(1)
        before_classroom = rest[:classroom_match.start()].strip()
        course_title, instructor = split_course_and_instructor(before_classroom)

    # 教員名の先頭ダッシュを除去 (e.g., "–山城 拓馬")
    if instructor:
        instructor = re.sub(r'^[–\-ー]+', '', instructor).strip()

    if not course_title:
        return None

    return {
        'course_code': course_code,
        'semester': semester,
        'course_title': course_title,
        'teaching_staff': instructor,
        'day_of_week': day,
        'period': period,
        'classroom': classroom,
    }


def split_course_and_instructor(text):
    """科目名と教員名を分割する

    教員名は末尾の "姓 名" or "姓 名（注釈）" パターン。
    3語以上の外国人名にも対応する。
    """
    # 末尾の括弧注釈 (非常勤) を一時退避
    suffix = ''
    m_suffix = re.search(r'（[^）]*）$', text)
    if m_suffix:
        suffix = m_suffix.group(0)
        text = text[:m_suffix.start()].strip()

    # テキストをスペースで分割し、後方から教員名部分を特定
    # 科目名の末尾は通常: 漢字/カタカナ/英数字/記号(Ⅰ,Ⅱ等)/括弧(（）)
    # 教員名の先頭は通常: 漢字姓 or カタカナ姓 or 英字姓
    # 境界の手がかり: 科目名にはスペース区切りが少ない。教員名は「姓 名」で2語以上

    parts = text.rsplit(None)
    if len(parts) < 3:
        # 2語以下: "科目名 教員姓名" と分割できない → 全体が科目名
        return text + (' ' + suffix if suffix else ''), ''

    # 後方から2語が教員名 (基本ケース)
    # ただし3語以上のケースも考慮: 先頭がカタカナ/英字なら教員名の一部の可能性
    # 戦略: 後方から走査し、教員名が続く限り遡る
    # 教員名の語: 漢字、カタカナ、英字で構成される語
    # 科目名の語: 上記に加えて数字、ローマ数字(Ⅰ-Ⅹ)、括弧を含む

    words = text.split()
    # 最低2語が教員名
    instructor_word_count = 2

    # 3語目以降もカタカナ or 英字のみなら教員名の可能性
    for i in range(len(words) - 3, -1, -1):
        word = words[i]
        # カタカナ/英字のみの語、またはダッシュ付きなら教員名の一部と判断
        is_katakana_or_alpha = re.match(r'^[ァ-ヶーA-Za-zＡ-Ｚａ-ｚ\s–\-]+$', word)
        # 短い漢字(1-4文字)でカタカナ語の直前 → 姓の可能性
        is_surname_before_katakana = (
            re.match(r'^[\u4e00-\u9fff]{1,4}$', word) and
            i + 1 < len(words) and
            re.match(r'^[ァ-ヶー]+$', words[i + 1])
        )
        if (is_katakana_or_alpha or is_surname_before_katakana) and len(word) <= 10:
            instructor_word_count = len(words) - i
        else:
            break

    # 教員名が全語になってしまう場合は2語に制限
    if instructor_word_count >= len(words):
        instructor_word_count = 2

    course_title = ' '.join(words[:-instructor_word_count])
    instructor = ' '.join(words[-instructor_word_count:])

    if suffix:
        instructor += suffix

    return course_title, instructor


def detect_pdf_type(page):
    """PDFの形式を判定する (grid: 留学生用グリッド形式, list: 学部用リスト形式)"""
    tables = page.extract_tables()
    if tables and len(tables[0]) > 0 and len(tables[0][0]) >= 21:
        return 'grid'
    return 'list'


def parse_grid_page(page, semester_label):
    """留学生用グリッド形式のページをパースする

    テーブル構造: 行=時限, 列=曜日×(時間割コード, 科目名, 教員, 教室)
    1セルに改行区切りで複数科目が入る場合がある。
    """
    records = []
    tables = page.extract_tables()
    if not tables:
        return records

    table = tables[0]
    # 行0: 曜日ヘッダー ['曜日', '月', None, None, None, '火', ...]
    day_row = table[0]
    days = []
    for cell in day_row:
        if cell and cell in DAYS:
            days.append(cell)

    # 行1: カラムヘッダー (スキップ)
    # 行2以降: データ (時限ごと)
    for row in table[2:]:
        # 先頭セル: "1時限\n(09:00\n～\n10:30)" など
        period_cell = row[0] or ''
        period_match = re.match(r'(\d)時限', period_cell)
        if not period_match:
            continue
        period = int(period_match.group(1))

        # 各曜日のデータ (4列ずつ: コード, 科目名, 教員, 教室)
        for day_idx, day in enumerate(days):
            base_col = 1 + day_idx * 4
            if base_col + 3 >= len(row):
                continue

            codes_cell = row[base_col] or ''
            titles_cell = row[base_col + 1] or ''
            staffs_cell = row[base_col + 2] or ''
            rooms_cell = row[base_col + 3] or ''

            codes = codes_cell.split('\n')
            titles = titles_cell.split('\n')
            staffs = staffs_cell.split('\n')
            rooms = rooms_cell.split('\n')

            # 各科目を展開
            count = max(len(codes), len(titles))
            for i in range(count):
                code = codes[i].strip() if i < len(codes) else ''
                title = titles[i].strip() if i < len(titles) else ''
                staff = staffs[i].strip() if i < len(staffs) else ''
                room = rooms[i].strip() if i < len(rooms) else ''

                if not code or not re.match(r'^[A-Za-z0-9]{10}$', code):
                    continue

                records.append({
                    'course_code': code,
                    'semester': semester_label,
                    'course_title': title,
                    'teaching_staff': staff,
                    'day_of_week': day,
                    'period': period,
                    'classroom': room,
                })

    return records


def detect_semester(page):
    """ページテキストから前期/後期を判定する"""
    text = page.extract_text() or ''
    if '後期' in text:
        return '後期'
    return '前期'


def extract_all(pdf_paths):
    """複数のPDFからデータを抽出する"""
    all_records = []
    for pdf_path in pdf_paths:
        print(f'処理中: {pdf_path}')
        with pdfplumber.open(pdf_path) as pdf:
            for page_num, page in enumerate(pdf.pages):
                pdf_type = detect_pdf_type(page)
                if pdf_type == 'grid':
                    semester = detect_semester(page)
                    records = parse_grid_page(page, semester)
                else:
                    records = parse_page(page)
                all_records.extend(records)
                if records:
                    print(f'  ページ {page_num + 1}: {len(records)}件 ({pdf_type})')
                else:
                    print(f'  ページ {page_num + 1}: 0件 (スキップ)')
    return all_records


def write_xlsx(records, output_path):
    """レコードをExcelファイルに出力する"""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = '時間割'

    # ヘッダー行
    headers = ['時間割コード', '開講区分', '科目名', '教員', '曜日', '時限', '教室']
    ws.append(headers)

    # データ行
    for record in records:
        ws.append([
            record['course_code'],
            record['semester'],
            record['course_title'],
            record['teaching_staff'],
            record['day_of_week'],
            record['period'],
            record['classroom'],
        ])

    wb.save(output_path)
    print(f'\n出力完了: {output_path} ({len(records)}件)')


def main():
    if len(sys.argv) < 3:
        print('Usage: python convert_pdf_to_xlsx.py <output_xlsx> <input_pdf> [<input_pdf2> ...]')
        sys.exit(1)

    output_path = sys.argv[1]
    pdf_paths = sys.argv[2:]

    records = extract_all(pdf_paths)
    write_xlsx(records, output_path)


if __name__ == '__main__':
    main()
