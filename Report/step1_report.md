# 1단계 구현 보고서: 냉장고 이미지 재료 인식

## 1. 개요

1단계는 사용자가 냉장고 사진을 업로드하면 이미지 인식 모델을 통해 사진 속 식재료를 추출하고, 사용자가 결과를 확인 및 수정할 수 있도록 하는 기능이다. 이 단계의 출력은 이후 2단계 레시피 생성의 입력 데이터로 사용된다.

## 2. 구현 범위

- 냉장고 이미지 업로드
- 업로드 이미지 미리보기
- OpenRouter API를 통한 이미지 분석 요청
- 인식된 재료 목록 표시
- 재료명, 수량, 신뢰도, 비고 수정
- 재료 직접 추가 및 삭제
- 2단계로 전달할 JSON 데이터 확인
- `.env`의 `OPENROUTER_API_KEY`를 서버에서만 사용

## 3. 사용 모델 및 API

- OpenRouter API: `https://openrouter.ai/api/v1/chat/completions`
- 모델 표시명: `Google: Gemini 3.1 Flash Lite`
- 모델 ID: `google/gemini-3.1-flash-lite`
- 인증 방식: `.env` 파일의 `OPENROUTER_API_KEY`

초기 PRD의 모델은 실제 OpenRouter endpoint 문제로 호출이 불가능했기 때문에, 사용자 요청에 따라 `Google: Gemini 3.1 Flash Lite`로 변경했다.

## 4. 구현 파일

### `app.py`

Python 표준 라이브러리만 사용해 로컬 웹 서버를 구현했다.

- `GET /`: `index.html` 제공
- `POST /api/recognize`: 이미지 data URL을 받아 OpenRouter API 호출
- 이미지 크기 제한: 최대 10MB
- API 키는 서버에서 `.env`를 읽어 사용
- 모델 응답은 JSON으로 파싱하고, 필요한 경우 코드블록 또는 본문 내 JSON도 추출
- 결과는 `ingredients`와 `unrecognized_items` 구조로 정규화

### `index.html`

브라우저 UI를 구현했다.

- JPG, PNG, WEBP 이미지 업로드
- 업로드 이미지 미리보기
- "재료 인식하기" 버튼으로 서버 API 호출
- 결과 테이블 표시
- 표에서 재료 정보 직접 수정
- 재료 직접 추가 및 삭제
- 2단계 전달용 JSON 확인

### `PRD_step1.md`

1단계 PRD의 사용 모델을 현재 구현 모델인 `google/gemini-3.1-flash-lite`로 갱신했다.

## 5. 실행 방법

WinPython을 사용해 다음 명령으로 실행한다.

```powershell
& "C:\winpython\WPy64-312101\python\python.exe" "app.py"
```

실행 후 브라우저에서 아래 주소로 접속한다.

```text
http://127.0.0.1:8000
```

## 6. 테스트 결과

### 서버 및 페이지 테스트

- 메인 페이지 접속 결과: `200 OK`
- 실행 주소: `http://127.0.0.1:8000`
- Python 문법 검사: 통과
- linter 오류: 없음

### OpenRouter 이미지 인식 API 테스트

테스트용 단색 이미지로 `/api/recognize`를 호출했다.

- HTTP 상태: `200 OK`
- 요청 모델: `google/gemini-3.1-flash-lite`
- 반환 모델: `google/gemini-3.1-flash-lite-20260507`
- 결과: 테스트 이미지는 단색 픽셀이므로 식재료가 없다고 판단
- 결론: API 호출, 모델 응답, JSON 파싱 흐름은 정상 작동

## 7. 보안 처리

- API 키는 `.env`에 저장하고 `.gitignore`에서 제외
- 클라이언트 JavaScript에는 API 키를 노출하지 않음
- OpenRouter API 호출은 `app.py` 서버에서만 수행
- `.env.example`에는 실제 키 대신 placeholder만 유지

## 8. 현재 제한 사항

- 실제 냉장고 사진에 대한 정성 테스트는 아직 별도로 수행하지 않음
- 로그인, 사용자 저장, 레시피 생성은 1단계 범위에서 제외
- 현재 서버는 개발용 로컬 서버이며 운영 배포용 서버가 아님
- 이미지 분석 품질은 모델 응답 품질과 사진 선명도에 영향을 받음

## 9. 다음 단계 제안

- 실제 냉장고 사진 여러 장으로 인식 정확도 테스트
- 인식 결과의 신뢰도 기준에 따른 UI 표시 개선
- 2단계 레시피 생성 화면과 데이터 전달 방식 연결
- API 오류 메시지를 사용자 친화적으로 세분화
