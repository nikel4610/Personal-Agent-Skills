import unittest

from scripts.check_windows_pilot import review_flags


class PilotReviewTests(unittest.TestCase):
    def test_two_entries_and_missing_result(self):
        text = '기록 위키\n- 담당 내용: 연결\n- 결과: 복구\n\n목록 도구\n- 담당 내용: 검사'
        self.assertEqual(review_flags('I', text), ['목록 도구'])
        self.assertEqual(review_flags('I', text + '\n- 결과: 제외'), [])

    def test_checklist_does_not_replace_missing_paragraph(self):
        text = '로그로 작업을 재개했다.\n**스킬 적용 체크리스트**\n원자료와 수신함 확인'
        self.assertEqual(review_flags('K', text), ['수신함', '원자료'])

    def test_excluded_name(self):
        text = '원자료를 수신함에 넣고 로그를 읽었다.'
        self.assertEqual(review_flags('K', text), [])
        self.assertEqual(review_flags('K', '별빛 ' + text), ['제외한 이름 재등장'])
