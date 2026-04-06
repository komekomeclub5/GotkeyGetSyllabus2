import yaml
import time
import os
from modules.timetable import TimeTable, TimeTableError
from modules.syllabus import Syllabus
from convert_pdf_to_xlsx import extract_all, write_xlsx


def load_config():
    with open('config.yml') as file:
        return yaml.safe_load(file)


def run_pdf_conversion(config):
    """PDF時間割表をExcelに変換する"""
    pdf_config = config.get('pdf_conversion', {})
    input_pdfs = pdf_config.get('input_pdfs', [])
    output_xlsx = pdf_config.get('output_xlsx', '')

    if not input_pdfs:
        print("PDF変換: input_pdfs が未設定のためスキップ")
        return

    existing_pdfs = [p for p in input_pdfs if os.path.exists(p)]
    if not existing_pdfs:
        print(f"PDF変換: 指定されたPDFが見つかりません: {input_pdfs}")
        return

    print(f"PDF変換: {len(existing_pdfs)}件のPDFを変換します")
    records = extract_all(existing_pdfs)
    write_xlsx(records, output_xlsx)


def run_syllabus_scraping(config):
    """シラバスをWebスクレイピングで取得する"""
    syllabus_config = config['syllabus']
    syllabus = Syllabus(
        urls=syllabus_config['urls'],
        import_path=syllabus_config.get('import_path', ''),
        export_path=syllabus_config['export_path'],
        text_bbox_setting=syllabus_config.get('text_bbox_setting', '')
    )
    syllabus.get_syllabus_by_group()


def run_timetable_merge(config):
    """時間割データとシラバスデータをマージする"""
    timetable = TimeTable(
        timetable_config=config['timetable'],
        syllabus_export_path=config['syllabus']['export_path']
    )
    timetable.process()


def main():
    os.makedirs('tmp/out', exist_ok=True)
    config = load_config()

    print("================================")

    # Step 1: PDF → Excel 変換 (input_pdfs が設定されている場合)
    run_pdf_conversion(config)

    # Step 2: シラバス取得
    start = time.time()
    run_syllabus_scraping(config)
    elapsed = time.time() - start
    print(f'シラバス取得: {elapsed:.1f}s')

    # Step 3: 時間割マージ
    try:
        run_timetable_merge(config)
    except TimeTableError as e:
        print(f"時間割処理でエラーが発生しました: {e}")
    except Exception as e:
        print(f"予期せぬエラーが発生しました: {e}")


if __name__ == "__main__":
    main()
