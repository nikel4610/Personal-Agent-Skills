# Personal Agent Skills

레시피 추천 모델을 새 포트폴리오로 옮기면서 코드 세 블록이 빠졌다. Codex가 저장한 문서에는 학습 그래프 두 장과 요약이 있었지만, 모델 설정을 어떻게 검증했는지 같은 구현 과정이 빠져 있었다. 이 일을 계기로 **문서 작성과 원본 대조를 분리하고, 각 설명이 최종 문서 어디에 남았는지 확인하는 절차**를 만들었다.

[레시피 추천 모델의 첫 저장본과 수정본 비교](examples/source-review.md) · [실제 대조 지침](skills/cortex-source-review/SKILL.md) · [Python 검증 코드](scripts/manage.py) · [테스트](tests)

## 문서 작업에서 달라진 점

| 확인할 내용 | 이전 | 변경 후 |
| --- | --- | --- |
| 어떤 내용을 보존했는가 | 제목과 그림이 있어도 구현 설명이 빠질 수 있었다 | 원본의 동작·조건·선택 이유를 최종 문단과 짝지어 본다 |
| 어디까지 확인했는가 | 완료 보고만으로는 검토 범위를 알기 어려웠다 | 본문 대조, 저장 확인, 화면 확인을 나눠 기록한다 |
| 다음 대화에서 무엇을 이어갈까 | 승인한 범위와 남은 일이 대화에 흩어져 있었다 | 인계문에 대상과 보존 조건, 미확인 항목을 함께 남긴다 |

[레시피 추천 모델의 첫 저장본](examples/source-review.md)에는 GridSearchCV로 설정을 비교했다고만 적혀 있었다. 원본 코드와 대조한 뒤 트리 깊이와 리프 수, 학습률을 바꾼 이유와 5겹 교차 검증 과정을 보완했다. 같은 방식으로 자료형 선택과 추천 순위 계산 과정도 복원했다.

## 업무별 스킬 5개

공통 기준은 [개인 지침](personal-instructions.md)에 두고, 작업에 따라 어떤 파일을 읽을지는 [선택 기준](adapters/codex/routing.md)에 정리했다. 아래는 실제 사용한 스킬 중 공개용으로 정리한 다섯 가지다.

| 작업 | 스킬 | 판단 기준 |
| --- | --- | --- |
| 요구 정리 | [planning](skills/cortex-planning/SKILL.md) | 이미 정한 조건과 추가로 결정할 사항을 구분한다 |
| 설계와 구현 | [engineering](skills/cortex-engineering/SKILL.md) | 검토만 요청했는지 변경까지 요청했는지에 따라 절차를 고른다 |
| 문서 이관 | [source-review](skills/cortex-source-review/SKILL.md) | 원본 항목마다 반영 위치를 찾고 누락을 보완한다 |
| 인계와 재개 | [work-context](skills/cortex-work-context/SKILL.md) | 이전 승인과 남은 검증을 현재 결과물과 대조한다 |
| 지침 관리 | [skill-authoring](skills/cortex-skill-authoring/SKILL.md) | 공통 규칙과 특정 상황에서만 필요한 절차를 분리한다 |

## Python으로 확인하는 범위

[manage.py](scripts/manage.py)는 스킬 이름, 설명, 문서 내부 링크와 외부 라이선스 파일의 해시를 검사한다. 시험본을 만들 때 공통 지침과 선택 기준을 `AGENTS.md`로 합치고, 스킬별 파일을 `.agents/skills/`에 넣는다. 이후 파일 목록과 각 파일의 바이트, SHA-256 목록을 원본과 비교한다.

이 검사는 배포 중 파일이 바뀌거나 빠졌는지 확인한다. 문장의 의미가 보존됐는지는 [행동 평가 사례 11개](docs/behavior-cases.md)처럼 원본과 응답을 직접 비교한다.

### 로컬 실행

저장소 루트에서 Python 3.12 이상으로 실행한다. 아래 명령은 표준 라이브러리만 사용하며 전역 설정을 변경하지 않는다.

```sh
python -X utf8 scripts/manage.py check
python -X utf8 scripts/manage.py stage staging/demo
python -X utf8 scripts/manage.py verify staging/demo
python -X utf8 -m unittest discover -s tests -v
```

처음 실행하면 `staging/demo/manifest.json`에서 파일별 해시를 볼 수 있다. 기존 폴더는 덮어쓰지 않는다. 다시 생성하려면 `stage`와 `verify`에 같은 새 폴더명을 지정한다.

### 선택 실험

- [작업 범위 검사](scripts/scope_hook.py)와 [테스트](tests/test_scope_hook.py)에서는 같은 파일 변경 요청을 검토 모드와 수정 모드에서 각각 처리한다. 도구 실행 전에 호출하는 실험용 훅으로, 시험본 생성만으로 활성화되지는 않는다.
- [Windows 실행 시험](scripts/check_windows_pilot.py)은 Windows용 Codex 패키지와 사용할 모델을 별도로 지정해야 한다. [대화 압축 시험](scripts/compact_trial.py)은 임시 문서에서 압축 전후에 승인한 파일의 첫 문장만 바뀌었는지 확인하도록 구성했다. 두 실험은 실제 모델 호출이 필요하며 위 단위 테스트에서는 가상 이벤트와 판정 로직을 검사한다.

[참고한 프로젝트와 라이선스](THIRD_PARTY_NOTICES.md)
