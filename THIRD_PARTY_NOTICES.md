# 외부 자료와 개작 범위

개인 작업에서 반복한 판단을 업무별 지침으로 나누고, 원본 대조와 인계 절차, Python 검사 도구, 테스트를 구성했다. 개발 절차와 문서 구성에는 아래 자료를 참고하고 일부 내용을 작업 환경에 맞게 재작성했다.

| 자료 | 참고한 내용 | 저작권 및 고지 |
| --- | --- | --- |
| [cursor/plugins · pstack](https://github.com/cursor/plugins/tree/41e400932eca14f289e7db717a70455256b6d388/pstack) | 기능 구현과 오류 수정의 분기, 작은 검증 단위, 기존 증상 재확인 | [MIT · Lauren Tan](third_party/pstack/LICENSE) |
| [mattpocock/skills](https://github.com/mattpocock/skills/tree/d65391149dbb5fe76478e76fa8d5122b2aa5a70e) | 요구 구체화, 설계 검토, 코드 리뷰, 조건부 참조와 스킬 작성 | [MIT · Matt Pocock](third_party/mattpocock/LICENSE) |

[출처 기록](docs/upstream-sources.json)은 초기 대조에 사용한 파일의 버전과 SHA-256을 담는다. 이후 참고한 모든 로컬 사본의 버전까지 확인한 것은 아니다. 이 저장소에는 외부 플러그인 전체나 외부 실행기를 포함하지 않았다. 두 MIT 고지는 해당 외부 자료에 적용된다.
