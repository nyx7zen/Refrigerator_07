# Refrigerator 07

냉장고 사진에서 식재료를 인식하고, 인식된 재료를 바탕으로 레시피를 추천하는 OpenRouter 기반 웹 애플리케이션입니다.

## 주요 기능

- 냉장고 이미지 업로드 및 미리보기
- OpenRouter 이미지 인식 모델을 통한 식재료 추출
- 인식된 재료 수정, 삭제, 직접 추가
- 재료와 조리 조건을 기반으로 레시피 추천
- Cursor agent 정의 파일 제공

## 실행 방법

WinPython을 사용해 로컬 서버를 실행합니다.

```powershell
& "C:\winpython\WPy64-312101\python\python.exe" "app.py"
```

브라우저에서 아래 주소로 접속합니다.

```text
http://127.0.0.1:8000
```

## 환경 변수

`.env.example`을 참고해 `.env` 파일을 생성합니다.

```text
OPENROUTER_API_KEY=your_openrouter_api_key_here
OPENROUTER_VISION_MODEL=openai/gpt-4o-mini
OPENROUTER_RECIPE_MODEL=deepseek/deepseek-v4-flash:free
```

`.env` 파일은 Git에 포함되지 않습니다.

## 문서

- `PRD_step1.md`: 이미지 기반 재료 인식
- `PRD_step2.md`: 재료 기반 레시피 생성
- `PRD_step3.md`: 사용자 프로필 및 레시피 저장
- `Report/step1_report.md`: 1단계 구현 보고서
