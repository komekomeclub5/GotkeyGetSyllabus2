import openpyxl as excel
import json
import os
from typing import Dict, Any


class TimeTableError(Exception):
    """時間割処理に関する例外クラス"""
    pass


class TimeTable:
    """時間割データを処理し、シラバスデータとマージするクラス

    時間割のExcelファイルからデータを読み込み、シラバスJSONとマージして
    時間割情報を含むJSONファイルを出力します。
    """

    def __init__(self, timetable_config, syllabus_export_path):
        """TimeTableクラスの初期化

        Args:
            timetable_config (dict): config.yml の timetable セクション
            syllabus_export_path (str): シラバスJSONの出力パス
        """
        self.config = timetable_config
        self.excel_path = timetable_config['import_path']
        self.output_path = timetable_config['export_path']
        self.syllabus_path = syllabus_export_path
        self.skip_rows = timetable_config['skip_rows']
        self.column_names = timetable_config['column_names']
        self.use_cols = timetable_config['use_cols']
        self._validate_paths()

    def _validate_paths(self):
        """パスの検証と出力ディレクトリの作成

        Raises:
            TimeTableError: 必要なファイルが見つからない場合
        """
        if not os.path.exists(self.excel_path):
            raise TimeTableError(f"時間割Excelファイルが見つかりません: {self.excel_path}")
        if not os.path.exists(self.syllabus_path):
            raise TimeTableError(f"シラバスJSONファイルが見つかりません: {self.syllabus_path}")

        output_dir = os.path.dirname(self.output_path)
        if output_dir:
            os.makedirs(output_dir, exist_ok=True)

    def _validate_excel_data(self, data: Dict[str, Any]) -> bool:
        """Excelデータの検証"""
        required_fields = ['day', 'classroom']
        if not all(data.get(field) for field in required_fields):
            return False
        day = data['day']
        if not isinstance(day, str) or len(day) < 2:
            return False
        return True

    @staticmethod
    def _process_instructor_name(name: str) -> str:
        """教員名から英語名を削除する"""
        if not isinstance(name, str):
            return name
        return name.split('／')[0].strip()

    @staticmethod
    def _process_day_period(day: str, period: float) -> str:
        """曜日時限を整形する"""
        if not (day and period):
            return None
        try:
            period_num = int(period)
            return f"{day}{period_num}"
        except (ValueError, TypeError):
            return None

    def read_excel_data(self) -> Dict[str, dict]:
        """Excelデータの読み込み"""
        try:
            book = excel.load_workbook(self.excel_path)
            sheet = book.worksheets[0]
        except Exception as e:
            raise TimeTableError(f"Excelファイルの読み込みに失敗しました: {e}")

        excel_data = {}
        processed_rows = 0
        skipped_rows = 0

        for row in range(self.skip_rows + 1, sheet.max_row + 1):
            try:
                row_data = {}
                for col, col_name in zip(self.use_cols, self.column_names):
                    row_data[col_name] = sheet[f'{col}{row}'].value

                if not row_data['course_code']:
                    skipped_rows += 1
                    continue

                course_code = str(row_data['course_code']).strip()
                if course_code.endswith('.0'):
                    course_code = course_code[:-2]
                course_code = course_code.zfill(10)

                day = row_data['day_of_week']
                period = row_data['period']
                day_period = self._process_day_period(day, period)
                if not day_period:
                    skipped_rows += 1
                    continue

                excel_data[course_code] = {
                    'day': day_period,
                    'classroom': row_data['classroom']
                }
                processed_rows += 1

                if not self._validate_excel_data(excel_data[course_code]):
                    raise TimeTableError(f"不正なデータ形式です: 行 {row}")

            except Exception:
                skipped_rows += 1
                continue

        return excel_data

    def merge_data(self):
        """データのマージと出力"""
        try:
            excel_data = self.read_excel_data()

            with open(self.syllabus_path, 'r', encoding='utf-8') as f:
                syllabus_data = json.load(f)

            merged_data = []
            required_syllabus_fields = ['course', 'courseCode', 'courseOfferedBy',
                                        'semesterOffered', 'mainInstructor']

            matched_count = 0
            for syllabus in syllabus_data:
                if not all(syllabus.get(field) for field in required_syllabus_fields):
                    continue

                course_code = str(syllabus.get('courseCode')).strip()
                if course_code and course_code in excel_data:
                    merged_item = {
                        'course': syllabus['course'],
                        'courseCode': course_code,
                        'courseOfferedBy': syllabus['courseOfferedBy'],
                        'day': excel_data[course_code]['day'],
                        'semesterOffered': syllabus['semesterOffered'],
                        'mainInstructor': self._process_instructor_name(syllabus['mainInstructor']),
                        'classroom': excel_data[course_code]['classroom']
                    }
                    merged_data.append(merged_item)
                    matched_count += 1
                else:
                    if syllabus.get('semesterOffered') == '集中':
                        continue
                    print(f"マッチング失敗: {course_code} - {syllabus.get('course')}")

            with open(self.output_path, 'w', encoding='utf-8') as f:
                json.dump(merged_data, f, ensure_ascii=False, indent=4)

        except Exception as e:
            raise TimeTableError(f"データのマージ中にエラーが発生しました: {e}")

    def process(self):
        """メイン処理の実行"""
        try:
            self.merge_data()
        except TimeTableError as e:
            print(f"エラーが発生しました: {e}")
            raise
        except Exception as e:
            print(f"予期せぬエラーが発生しました: {e}")
            raise
