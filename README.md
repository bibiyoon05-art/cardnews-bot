# 매일 이슈 카드뉴스 → 인스타그램 자동 게시

매일 11:00(KST) 초안 생성 → 13:00 자동 게시. 그 사이에 수정하거나 멈출 수 있다.
카드는 표지 + 뉴스 8개 + 마무리 = 10장(인스타 캐러셀 최대 10장).

## 1. GitHub에 올리기
1. github.com 로그인 → 우측 상단 + → New repository
   - 이름 예: cardnews-bot / **Public 선택**(인스타그램이 이미지를 가져가려면 공개 주소가 필요) → Create
2. zip 파일을 내 컴퓨터에서 **압축 해제**한다. (GitHub에 zip째로 올리면 안 됨)
3. 저장소 화면 → Add file → Upload files → 풀린 폴더 안의 `main.py`, `render.py`, `requirements.txt`, `README.md` 를 끌어다 놓고 Commit changes
4. 워크플로 3개는 숨김 폴더(.github)라 업로드가 안 될 수 있으니 직접 만든다.
   Add file → Create new file → 파일 이름 칸에 `.github/workflows/1-draft.yml` 입력(슬래시를 치면 폴더가 만들어짐)
   → 압축 푼 폴더의 같은 이름 파일 내용을 복사해 붙여넣기 → Commit.
   `2-publish.yml`, `3-rerender.yml`도 똑같이 반복한다.
5. Settings → Actions → General → Workflow permissions → **Read and write permissions** 선택 → Save

## 2. 키 등록 (Settings → Secrets and variables → Actions)
- Secrets: `ANTHROPIC_API_KEY`, `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN`(1차: 무료 AI 이미지), `PIXABAY_API_KEY`(대안: 무료 스톡 사진), `IG_USER_ID`, `IG_ACCESS_TOKEN`
- Variables: `ACCOUNT_HANDLE`(예: @mybrand)

## 3. 인스타그램 준비
인스타그램을 프로페셔널(비즈니스/크리에이터) 계정으로 전환하고, 메타 개발자 사이트에서 앱을 만들어 게시 권한(instagram_business_content_publish)과 액세스 토큰, 계정 ID를 발급받는다.
메타 문서 "Instagram Platform > Content Publishing"을 따른다. 토큰은 만료되므로(보통 약 60일) 갱신 일정을 정해 둔다.

## 4. 처음 테스트
Actions 탭 → `1-draft` → Run workflow → 끝나면 `drafts` 브랜치의 cards 폴더에서 이미지를 확인 →
`2-publish`를 수동 실행해서 실제 게시가 되는지 한 번 확인한다.

## 5. 수정하고 싶을 때 (13:00 전)
- **글 수정:** 저장소에서 브랜치를 `drafts`로 바꾼 뒤 `items.json`의 문구를 연필 아이콘으로 고쳐 Commit → Actions의 `3-rerender` 실행 → 카드가 다시 만들어진다. 캡션은 `caption.txt`를 직접 고친다.
- **오늘 게시 취소:** `drafts` 브랜치에서 Add file → Create new file → 이름 `HOLD` → Commit. (다음 날 초안이 새로 만들어지며 자동으로 사라진다.)
- **며칠 멈추기:** Settings → Variables에 `PAUSE` = `true` 추가. 재개하려면 삭제.
- **게시 후:** 캡션은 인스타 앱에서 수정할 수 있다. 이미지를 바꾸려면 삭제 후 다시 올려야 한다.

## 주의
- 요약은 RSS 제목·요약만 보고 쓰므로 오류가 있을 수 있다. `items.json`의 url로 원문을 확인할 수 있다.
- GitHub 예약 실행은 몇 분~수십 분 늦을 수 있다. 게시가 실패하면 GitHub가 이메일로 알려준다.
- AI 이미지 사진에는 "AI 생성 이미지" 표기와 캡션 안내가 자동으로 들어간다.

## 이미지 생성 서비스 (위에서부터 순서대로 시도)
1. **Cloudflare Workers AI (FLUX.1 schnell)**: 무료 구간(하루 10,000 뉴런) 안에서 사용. Account ID와 Workers AI 권한이 있는 API 토큰이 필요하다.
2. **무료 스톡 사진**: 1번이 실패한 카드에만 쓴다. Pixabay(무료 키, `PIXABAY_API_KEY`)를 먼저, 키가 있으면 Pexels(`PEXELS_API_KEY`)를 쓴다. 단, Pexels는 현재 새 API 키 발급이 중단된 상태일 수 있다.
3. **그라데이션 배경**: 둘 다 실패하면 대체.
- 스톡 사진을 쓴 카드에는 "사진: Pixabay" 표기가 들어가고, 캡션에 사진가 크레딧이 자동으로 붙는다(서비스 이용 조건). AI 이미지에는 "AI 생성 이미지" 표기가 들어간다.
- 스톡만 쓰려면 변수 `IMAGE_PROVIDER=stock`. 유료 대안은 `gemini`(+`GEMINI_API_KEY`), `openai`(+`OPENAI_API_KEY`).

## 인스타그램 연결 전에는 (수동 게시 모드)
`2-publish.yml`은 나중에 만들어도 된다. 만들어 두었더라도 인스타그램 키(`IG_USER_ID`, `IG_ACCESS_TOKEN`)가 없으면 자동으로 건너뛴다.
이 경우 매일 `1-draft`가 끝난 뒤 Actions 실행 화면 하단 **Artifacts**에서 `cardnews-번호`를 내려받으면 카드 10장(cards 폴더)과 `caption.txt`가 들어 있다. 확인 후 인스타그램에 직접 올리면 된다.
