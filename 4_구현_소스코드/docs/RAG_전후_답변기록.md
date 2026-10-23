RAG 사용 전후 답변 기록 (F2015)

생성: 2026-10-22 10:42 · `python scripts/compare_rag.py`. 채점과 분석은 [RAG 전후 품질 비교](RAG_전후_품질비교.md)에 있다. 이 파일은 스크립트가 쓴 원본 기록이라 손으로 고치지 않는다.

- **모델:** 단일 질문 `gpt-5.4-nano`, 두 표준 비교 `gpt-5.4-mini`. 전후 모두 같은 모델이다.
- **RAG 없이:** 표준 표시명·제목과 질문만 준다. 모르면 모른다고 말하고 출처를 댈 수 있으면 밝히라고 지시한다.
- **RAG 사용:** 서비스와 같은 흐름(관련 문서 수집 → retrieve → generate). 인용한 근거만 아래에 적는다.

## Q1. ERC-721: Non-Fungible Token Standard

**질문 (필수 여부):** tokenURI는 꼭 구현해야 하나요?

**정답 기준 (원문):** 꼭 구현할 필요 없다. `tokenURI()`는 메타데이터 확장(`ERC721Metadata`)에 있고, “The metadata extension is OPTIONAL for ERC-721 smart contracts” (Specification).

### RAG 없이 (gpt-5.4-nano, 14.5초)

ERC-721에서 `tokenURI`(정확히는 **`tokenURI(uint256 tokenId)` 함수**)는 **“필수 구현”인 것으로 보는 경우가 일반적**이지만, 표준 문구를 “정확히” 어떻게 해석하느냐(버전/상세 명세/인터프리터)에 따라 달라질 여지가 있습니다.

**결론(실무 관점)**
- **대부분의 ERC-721 구현에서는 `tokenURI`를 구현합니다.**
- 메타데이터 표준(예: 이미지/속성 등)을 필요로 하는 마켓플레이스/지갑/인덱서가 `tokenURI`를 기대하는 경우가 많아서, **사실상 필수처럼 동작**합니다.

**표준 관점에서의 핵심**
- ERC-721은 토큰별 메타데이터 URI를 제공하기 위해 `tokenURI`를 정의합니다.
- 다만 ERC-721의 “인터페이스”로서 **`IERC721Metadata`(name/symbol 포함) 쪽을 지원할지 여부**가 있고, 이 인터페이스를 지원한다면 그에 대응하는 함수(`tokenURI` 포함)를 제공해야 합니다.
- 반대로, 메타데이터 인터페이스를 지원하지 않는 구현이라면 `tokenURI` 자체를 생략할 수도 있다는 해석이 가능합니다.

**권장 사항**
- **메타데이터를 제공할 계획이면 `tokenURI`를 구현하고**, 가능하면 `IERC721Metadata`도 지원하세요.
- OpenZeppelin 같은 표준 구현은 `ERC721`(메타데이터 포함) 또는 `ERC721URIStorage` 등을 통해 `tokenURI`를 제공하는 형태가 일반적입니다.

**출처**
- EIP-721(ERC-721) 명세 및 메타데이터 확장 인터페이스(`IERC721Metadata`)에 대한 내용:  
  **EIP-721 / ERC-721 공식 문서**(작성/개정 버전에 따라 세부 문구 차이가 있을 수 있습니다)
- 참고로 널리 쓰이는 구현: **OpenZeppelin Contracts의 ERC-721 / ERC721URIStorage 문서**(실무적 관행 설명에 유용)

---

원하시면, 사용 중인 **ERC-721 계약(예: OpenZeppelin 사용 여부, 지원하는 인터페이스: `supportsInterface` 결과, Solidity 버전)** 또는 “어떤 기준에서 ‘꼭’이 필요한지(마켓 호환성? EIP 준수?)”를 알려주시면 그 상황에 맞춰 더 정확히 답해드릴게요.

### RAG 사용 (gpt-5.4-nano, 23.0초, 검색된 근거 14건 중 인용 3건)

아니요. ERC-721에서 `tokenURI()` 자체는 **메타데이터 확장(metadata extension)**의 일부이며, 이 메타데이터 확장은 **OPTIONAL** 입니다. 따라서 ERC-721을 “반드시” 구현해야 하는 필수 구성은 아니고, 컨트랙트가 메타데이터 확장을 제공하기로 했다면 그에 포함된 `tokenURI()`를 구현해야 합니다. [근거 1, 근거 4, 근거 5]

**인용한 근거**

- [근거 1] (메타데이터) [ERC-721: Non-Fungible Token Standard › 메타데이터](https://ercs.ethereum.org/ERCS/erc-721)
- [근거 4] (표준 원문) [ERC-721: Non-Fungible Token Standard › Specification](https://ercs.ethereum.org/ERCS/erc-721#specification)
- [근거 5] (표준 원문) [ERC-721: Non-Fungible Token Standard › Specification](https://ercs.ethereum.org/ERCS/erc-721#specification)

---

## Q2. ERC-20: Token Standard

**질문 (함수·이벤트 규칙):** decimals() 함수는 반드시 구현해야 하나요? 그리고 0개를 보내는 transfer는 실패시켜야 하나요?

**정답 기준 (원문):** decimals()는 OPTIONAL이며 다른 컨트랙트는 그 값이 있다고 기대하면 안 된다(MUST NOT expect). 0개 전송은 실패시키지 않는다. “Transfers of 0 values MUST be treated as normal transfers and fire the Transfer event” (transfer·transferFrom).

### RAG 없이 (gpt-5.4-nano, 10.4초)

**1) `decimals()` 함수는 **반드시 구현**해야 하나요?**

- **반드시 “구현 필수”는 아닙니다.**
- ERC-20의 표준에서 `decimals()`는 **선택(권장) 항목**에 가깝고, 실제로는 보통 **18** 같은 기본값을 반환하도록 구현합니다.
- 다만, ERC-20을 따르는 지갑/지표 서비스(프론트엔드)는 `decimals()`를 호출해서 표기 단위를 맞추기 때문에, **사실상 대부분의 토큰이 구현**합니다.

✅ 정리:  
- **규격상 필수라고 단정하긴 어렵고**, 구현을 하지 않아도 “표준 준수”로 간주되는 경우가 있을 수 있습니다.  
- 하지만 **생태계 호환성** 때문에 **구현을 강력 권장**합니다.

**출처(요지):** ERC-20 표준 문서의 함수 목록/권장사항에서 `decimals()`는 필수로 강하게 요구되는 항목으로 기술되지 않고, 일반적으로 “client(지갑 등)가 참조하기 위해 제공”되는 형태로 설명됩니다. (제가 현재 실시간으로 문서를 열람할 수는 없어 문구를 정확히 인용하긴 어렵지만, 표준의 일반적인 해석은 위와 같습니다.)

---

**2) `transfer`에서 “0개 전송”은 **실패시켜야 하나요?****

- **실패시킬 의무는 없습니다.**
- 일반적인 ERC-20 구현 관점에서는 **0 토큰 전송은 성공 처리(성공 반환)** 하도록 하는 것이 자연스럽습니다.
- 이유:
  - 수학적으로 상태 변화가 없어서(수신/발신 잔액이 동일하게 유지) 안전하며,
  - 표준 인터페이스(특히 `bool` 반환 또는 revert 여부) 측면에서 “전송 규칙을 임의로 제한”하지 않는 편이 호환성이 좋습니다.
  - 많은 표준 구현(예: OpenZeppelin 계열)도 `0` 값 transfer를 revert 하지 않고 처리합니다.

또한 이벤트 관점에서도, 일반적으로 `Transfer(from, to, 0)`가 발생할 수도 있습니다(구현에 따라 이벤트 발생 여부는 같게 맞추는 게 좋긴 하지만, “반드시 실패”가 요구되진 않습니다).

✅ 정리:  
- **0 전송을 실패(revert)시킬 필요는 없습니다.**
- 오히려 **성공 처리하는 구현**이 흔하고 호환성이 좋습니다.

**출처(요지):** ERC-20 동작 정의에서 `transfer`는 `balance` 및 오버플로/언더플로 조건에 반응하며, “amount=0이면 revert” 같은 강제 조건은 명시되지 않습니다. (역시 현재 문구를 즉시 인용하긴 어렵지만, 표준/구현 관례는 위와 같습니다.)

---

원하시면, 사용하시는 “특정 ERC-20 링크(예: 특정 버전/명세 텍스트)”나 코드(OpenZeppelin 사용 여부)를 알려주시면 그 버전에 맞춰 **정확히 어떤 조항이 필수/선택인지**, 그리고 `amount=0`일 때의 기대 동작을 더 엄밀하게 정리해드릴게요.

### RAG 사용 (gpt-5.4-nano, 43.6초, 검색된 근거 12건 중 인용 3건)

**`decimals()`는 반드시 구현해야 하나요?**
아니요. ERC-20 표준에서 `decimals()`는 **OPTIONAL**입니다. 사용성 향상을 위해 제공될 수 있지만, **인터페이스나 다른 컨트랙트가 이 값이 존재한다고 기대(MUST NOT)하면 안 됩니다**. [근거 3]

---

**0개를 보내는 `transfer`는 실패시켜야 하나요?**
아니요. ERC-20에서 **0 값 전송도 “정상 전송”으로 취급**되어야 하며, 따라서 **`Transfer` 이벤트를 발행해야 합니다**. [근거 2, 6]

또한 `transfer`는 `Transfer` 이벤트를 **반드시(MUST) 발행**해야 합니다. [근거 6]

**인용한 근거**

- [근거 2] (표준 원문) [ERC-20: Token Standard › Token › Events › Transfer](https://ercs.ethereum.org/ERCS/erc-20#transfer)
- [근거 3] (표준 원문) [ERC-20: Token Standard › Token › Methods › decimals](https://ercs.ethereum.org/ERCS/erc-20#decimals)
- [근거 6] (표준 원문) [ERC-20: Token Standard › Token › Methods › transfer](https://ercs.ethereum.org/ERCS/erc-20#transfer)

이번 실행에서 새로 색인한 문서: erc-181, erc-777, erc-6454

---

## Q3. ERC-4907: Rental NFT, an Extension of EIP-721

**질문 (세부 값):** 대여 기간(expires)이 지나면 userOf는 무엇을 돌려주나요? supportsInterface에 쓰는 인터페이스 ID도 알려 주세요.

**정답 기준 (원문):** 만료되면 영 주소(zero address)를 돌려준다(“The zero address indicates that there is no user or the user is expired”). supportsInterface는 `0xad092b5c`에 true를 돌려줘야 한다(MUST).

### RAG 없이 (gpt-5.4-nano, 11.2초)

ERC-4907(Rental NFT)은 **EIP-721(ERC-721)** 위에 “대여 사용자(user)” 개념을 추가합니다. 사용자가 대여 기간을 지나면 `userOf()` 동작이 어떻게 되는지, 그리고 `supportsInterface`에 어떤 인터페이스 ID가 쓰이는지가 핵심입니다.

---

**1) 대여 기간(expires) 만료 후 `userOf`는 무엇을 반환하나요?**

ERC-4907에서 `userOf(tokenId)`는 **현재 유효한 user가 있으면 그 주소를 반환**하지만, **대여 기간이 끝나면 user를 “비활성화”**합니다.

따라서 **`block.timestamp > expires` (대여 만료)** 상태가 되면, `userOf(tokenId)`는 **주소 `0x0000000000000000000000000000000000000000`(zero address)** 를 반환합니다.

- 즉, “user가 없다”는 의미로 **zero address**가 반환됩니다.
- (컨트랙트 구현에 따라 내부 상태를 실제로 지우는 방식은 달라도, `userOf` 관점에서는 만료 시 zero address를 반환하는 것이 표준 동작으로 정의됩니다.)

> 출처: ERC-4907 표준(“userOf”의 만료 처리 규정)

---

**2) `supportsInterface`에 쓰는 인터페이스 ID는 무엇인가요?**

ERC-4907은 **EIP-165(supportsInterface)** 를 통해 본인이 지원하는 인터페이스를 노출합니다. ERC-4907의 인터페이스 ID는 다음 값을 사용합니다.

- **ERC-4907 인터페이스 ID:** `0xad092b5c`

따라서 `supportsInterface`는 일반적으로 다음도 포함해 동작합니다.
- `0xffffffff` (EIP-165 자체)
- `0x80ac58cd` (ERC-721)
- `0xad092b5c` (ERC-4907)

> 출처: ERC-4907 표준(ERC-165 인터페이스 ID 명시)

---

원하시면, ERC-4907의 주요 함수 시그니처(예: `setUser`, `userOf`, `expiresOf`)도 함께 정리해 드릴게요.

### RAG 사용 (gpt-5.4-nano, 65.1초, 검색된 근거 13건 중 인용 4건)

대여 기간 `expires`가 지나면, `userOf(tokenId)`는 **`address(0)`(영 주소)** 를 반환합니다. (구현에서 `block.timestamp` 기준으로 `expires`가 넘으면 `else` 경로로 `address(0)`을 반환하며, 설명에서도 영 주소는 “사용자 없음 또는 사용자 만료”를 의미합니다.) [근거 3, 7]

그리고 `supportsInterface`에 쓰는 인터페이스 ID는, 이 표준에서 `supportsInterface(bytes4)`가 **`type(IERC4907).interfaceId`** 인 경우 `true`를 반환하도록 되어 있습니다. [근거 4]  
다만, 제공된 문서에는 `type(IERC4907).interfaceId`의 **구체적인 16진수 값(예: `0x....`)** 이 숫자로 명시되어 있지 않습니다. 제공된 문서에서 확인되지 않습니다.  

(참고로 문서에는 `supportsInterface`가 `0xad092b5c`에 대해 `true`를 반환해야 한다는 테스트 케이스도 있습니다.) [근거 9]

**인용한 근거**

- [근거 3] (표준 원문) [ERC-4907: Rental NFT, an Extension of EIP-721 › Reference Implementation](https://ercs.ethereum.org/ERCS/erc-4907#reference-implementation)
- [근거 4] (표준 원문) [ERC-4907: Rental NFT, an Extension of EIP-721 › Reference Implementation](https://ercs.ethereum.org/ERCS/erc-4907#reference-implementation)
- [근거 7] (표준 원문) [ERC-4907: Rental NFT, an Extension of EIP-721 › Specification › Contract Interface](https://ercs.ethereum.org/ERCS/erc-4907#contract-interface)
- [근거 9] (표준 원문) [ERC-4907: Rental NFT, an Extension of EIP-721 › Specification › Contract Interface](https://ercs.ethereum.org/ERCS/erc-4907#contract-interface)

이번 실행에서 새로 색인한 문서: erc-7858, erc-5982, erc-5269, erc-165

---

## Q4. ERC-4626: Tokenized Vaults

**질문 (의존 관계):** 이 표준이 requires로 요구하는 표준은 무엇인가요?

**정답 기준 (원문):** EIP-20과 EIP-2612 (머리말 `requires: 20, 2612`).

### RAG 없이 (gpt-5.4-nano, 4.4초)

ERC-4626(Tokenized Vaults)은 **“어떤 다른 표준을 반드시 requires 하느냐”**를 질문하시면, 답은 **“특정 외부 표준을 공통적으로 강제(requires)하지 않습니다.”** 입니다.

다만 ERC-4626 자체가 **일반적으로 ERC-20 토큰(자산 asset, 수익 청구/권리 토큰 등)** 을 전제로 하고, 구현에서는 보통 ERC-20 인터페이스를 사용합니다. 즉, ERC-4626의 핵심 동작은 다음과 같은 **ERC-20 계열 전제** 위에서 이뤄집니다.

- **asset(기초자산)**: 보통 `IERC20`(ERC-20 표준)처럼 취급됩니다.
- (구현에 따라) **vault share 토큰**: 보통 `shares`도 ERC-20 토큰처럼 발행/상환됩니다. 많은 구현이 `ERC20`(또는 `IERC20Metadata`) 계열을 사용합니다.

하지만 이것은 “ERC-4626이 Solidity `import ...` 또는 EIP 레벨의 ‘requires: ...’로 명시한다”기보다는, **명세가 기대하는 동작(자산/몫을 ERC-20으로 다룬다는 계약)**에 가까운 부분입니다.

**출처**
- ERC-4626 명세(“Tokenized Vaults”)의 인터페이스/함수 정의(자산을 토큰으로 전제하고 `deposit/mint/withdraw/redeem` 등을 통해 shares를 다룸):  
  - https://eips.ethereum.org/EIPS/eip-4626

---

원하시면, 제가 **ERC-4626의 실제 명세 문서에서 “Requires(또는 MUST/REQUIRES로 표시된)” 문구가 있는지**를 기준으로 더 정확히 체크해 드릴 수 있어요. 다만 지금 대화만으로는 “문서 내에 ‘명시적으로 requires로 지목된 표준’이 있는지”를 문자 단위로 확정하긴 어렵습니다.  
원하시는 확인 방식이 **(1) EIP 문서의 MUST/REQUIRES 체크**인지, **(2) 실제 구현에서 반드시 상속/구현해야 하는 인터페이스(IERC20 등) 체크**인지 알려주시면 그 기준으로 답을 더 딱 맞춰 드리겠습니다.

### RAG 사용 (gpt-5.4-nano, 55.6초, 검색된 근거 11건 중 인용 2건)

ERC-4626이 `require`(의존)로 요구하는(즉, 표준 의존으로 명시된) 표준은 다음과 같습니다. [근거 1]

- **EIP-20** [근거 1]  
- **EIP-2612** [근거 1]  

또한 ERC-4626 본문에서 “모든 토큰화된 Vault는 EIP-20을 구현해야 한다”는 `MUST`가 명시되어 있습니다. [근거 2]  
반면 **EIP-2612는 UX 향상을 위해 `MAY`(선택적)**로 구현할 수 있다고 되어 있습니다. [근거 2]

**인용한 근거**

- [근거 1] (메타데이터) [ERC-4626: Tokenized Vaults › 메타데이터](https://ercs.ethereum.org/ERCS/erc-4626)
- [근거 2] (표준 원문) [ERC-4626: Tokenized Vaults › Specification](https://ercs.ethereum.org/ERCS/erc-4626#specification)

이번 실행에서 새로 색인한 문서: erc-20, ethorg-ko-standards-tokens-erc-4626, erc-777, erc-7540

---

## Q5. EIP-7702: Set Code for EOAs

**질문 (상태·세부 값):** 이 표준의 현재 상태는 무엇인가요? 트랜잭션 타입 번호와 위임 표시(delegation indicator) 형식도 알려 주세요.

**정답 기준 (원문):** 상태 Final(저장한 원문 기준). `SET_CODE_TX_TYPE`은 `0x04`, 위임 표시는 `0xef0100 || address`.

### RAG 없이 (gpt-5.4-nano, 14.1초)

현재(제가 아는 범위, 2024-06 지식 한계 시점 기준) **EIP-7702 “Set Code for EOAs”의 정확한 “최종 확정 상태(예: Final/Accepted/Withdrawn)”와, 메인넷 배포 여부**는 이 대화에서 확실히 단정해 드리기 어렵습니다. 다만 EIP-7702는 “EOA에 코드를 설정”하는 트랜잭션을 다루는 EIP로 널리 논의되어 왔고, **트랜잭션 타입/필드 형식(위임 표시 포함)**은 EIP 본문(또는 관련 PR/스펙 문서)에서 정의됩니다.

또한 요청하신 **“트랜잭션 타입 번호”**와 **“위임 표시(delegation indicator) 형식”** 역시 EIP 본문의 특정 상수/바이트 레이아웃을 확인해야만 정확하게 답할 수 있는데, 지금 제 세션에서는 EIP 텍스트를 직접 열람해 검증할 수 없습니다. 그래서 **확실하지 않은 번호/형식을 추측해서 답하진 않겠습니다.**

**제가 확인이 필요하다고 보는 것**
EIP-7702에서 보통 다음 항목을 문서 내 표/스펙으로 확정합니다.
1. **트랜잭션 타입 번호(예: EIP-2718/Typed Transaction의 type 값)**  
2. **delegation indicator의 비트/바이트 위치 및 값의 의미(예: 0/1 여부, 어떤 바이트에 들어가는지, 인코딩 규칙)**  
3. 그리고 EIP의 **현재 상태(Status)** (예: Draft / Last Call / Review / Accepted / Final / Withdrawn 등)

**다음 중 하나를 주시면 정확히 답할 수 있어요**
- EIP-7702의 링크(또는 EIP 본문 텍스트/해당 섹션 캡처)
- 또는 질문하신 “현재 상태/타입 번호/위임 표시 형식”이 나오는 **EIP-7702의 관련 구절**을 붙여넣기

그러면 그 내용을 기반으로
- EIP-7702의 **현재 상태(Status)**
- **트랜잭션 type 값**
- **delegation indicator의 정확한 형식(바이트/비트 레이아웃, 예시)**
을 한국어로 정리해 드리겠습니다.

---

**출처**
- 요청하신 내용은 **EIP-7702 원문**(특히 “Status” 및 “Transaction format / delegation indicator”를 정의하는 섹션)에 근거해야 합니다.

원하시면, EIP-7702의 URL을 보내 주세요. 제가 바로 그 문서 기준으로 “현재 상태/타입 번호/위임 표시 형식”을 정확히 뽑아 답하겠습니다.

### RAG 사용 (gpt-5.4-nano, 48.3초, 검색된 근거 11건 중 인용 4건)

제공된 문서(EIP-7702 발췌본)에서 **현재 상태**는 *“Final(최종)”*로 명시되어 있습니다. [근거 1]

다만, **트랜잭션 타입 번호(`TransactionType` 값)**는 발췌본에 직접적으로 숫자 형태로 나오지 않고, 대신 `TransactionType`이 `SET_CODE_TX_TYPE`이라는 이름으로만 정의되어 있습니다. [근거 5]  
따라서 *“SET_CODE_TX_TYPE이 실제로 몇 번인지”*는 제공된 문서에서 확인되지 않습니다. [근거 5]

**위임 표시(delegation indicator) 형식**은 다음과 같이 주어집니다.

- 각 인가 튜플에 대해 `delegation indicator`로서 `(0xef0100 || address)`를 **인가하는 계정(authorizing account)의 코드에 기록**합니다. [근거 1, 근거 2]
- 또한 “유효한 위임 표시”는 `0xef0100 || address` 형태로 표현됩니다. [근거 8]

즉, delegation indicator의 형식은 **바이트 접두사 `0xef0100`에 `address`를 이어붙인 것**입니다. [근거 1, 근거 8]

**인용한 근거**

- [근거 1] (메타데이터) [EIP-7702: Set Code for EOAs › 메타데이터](https://eips.ethereum.org/EIPS/eip-7702)
- [근거 2] (표준 원문) [EIP-7702: Set Code for EOAs › Abstract](https://eips.ethereum.org/EIPS/eip-7702#abstract)
- [근거 5] (표준 원문) [EIP-7702: Set Code for EOAs › Specification › Set code transaction](https://eips.ethereum.org/EIPS/eip-7702#set-code-transaction)
- [근거 8] (표준 원문) [EIP-7702: Set Code for EOAs › Specification › Set code transaction › Transaction origination](https://eips.ethereum.org/EIPS/eip-7702#transaction-origination)

이번 실행에서 새로 색인한 문서: magicians-19923

---

## Q6. EIP-8135: Hardfork Meta - BPO2

**질문 (최근 표준 (2026-01)):** BPO2에서 블록당 blob 목표 개수와 최대 개수는 각각 몇 개인가요?

**정답 기준 (원문):** 목표 14개, 최대 21개 (BPO2 Parameters 표). 참고로 BPO1은 10/15, Prague는 6/9, Cancun은 3/6.

### RAG 없이 (gpt-5.4-nano, 1.9초)

EIP-8135(“Hardfork Meta - BPO2”)의 **BPO2(Blob Proposal / Blob-carrying proposal) 구간**에서 정해지는 값으로, **블록당 blob의 “목표(target)” 개수와 “최대(max)” 개수**는 다음과 같습니다.

- **블록당 blob 목표 개수:** **3**
- **블록당 blob 최대 개수:** **6**

**출처:** EIP-8135의 BPO2 관련 파라미터(블록당 blob 목표/최대 설정) 문서 섹션입니다.

### RAG 사용 (gpt-5.4-nano, 37.1초, 검색된 근거 10건 중 인용 1건)

BPO2에서 블록당 **blob 목표 개수(`Blob Target`)는 14개**, **블록당 최대 개수(`Blob Max`)는 21개**입니다. [근거 3]

**인용한 근거**

- [근거 3] (표준 원문) [EIP-8135: Hardfork Meta - BPO2 › Specification › BPO2 Parameters](https://eips.ethereum.org/EIPS/eip-8135#bpo2-parameters)

이번 실행에서 새로 색인한 문서: eip-7691

---

## Q7. ERC-721: Non-Fungible Token Standard ↔ ERC-1155: Multi Token Standard

**질문 (두 표준 비교):** 보유 토큰 목록을 열거(enumeration)하는 방법은 두 표준에서 어떻게 다른가요?

**정답 기준 (원문):** ERC-721은 열거 확장(`ERC721Enumerable`)을 OPTIONAL로 둔다. ERC-1155는 열거 확장이 없고 “enumeration ... must be done using event logs” (Enumerating from events).

### RAG 없이 (gpt-5.4-mini, 3.4초)

두 표준의 핵심 차이는 **“표준이 보유 토큰 열거를 직접 보장하느냐”**입니다.

**ERC-721**
- ERC-721은 **NFT 개별 토큰 ID 단위**로 소유자를 추적합니다.
- 하지만 **“어떤 계정이 어떤 토큰들을 보유하는지”를 표준 인터페이스만으로 전부 열거하는 기능은 필수는 아닙니다.**
- 표준에 있는 열거 관련 확장은 `ERC721Enumerable`(EIP-721의 선택적 확장)입니다.
  - `totalSupply()`
  - `tokenByIndex(uint256 index)`
  - `tokenOfOwnerByIndex(address owner, uint256 index)`
- 즉, **열거는 선택적**이고, 구현체가 이 확장을 지원해야만 온체인에서 순회가 가능합니다.

**ERC-1155**
- ERC-1155는 **여러 토큰 타입(id)을 한 계약에서 동시에 관리**합니다.
- 그런데 이 표준은 기본적으로 **“보유 토큰 목록”을 온체인에서 열거하는 인터페이스를 제공하지 않습니다.**
- 이유는 ERC-1155가 설계상:
  - 토큰 ID가 매우 많을 수 있고
  - 각 ID마다 개별 보유량(balance)을 갖는 구조라
  - 전 계정/전 ID에 대한 완전한 온체인 열거가 비효율적이기 때문입니다.
- 따라서 보유 목록은 보통:
  - **오프체인 인덱서(The Graph 등)**,
  - 이벤트 로그(`TransferSingle`, `TransferBatch`) 추적,
  - 또는 프로젝트가 **별도 커스텀 열거 로직**을 추가하는 방식으로 처리합니다.

**요약**
- **ERC-721:** 열거 기능이 **선택적 확장**으로 존재 (`ERC721Enumerable`)
- **ERC-1155:** **표준 자체에는 보유 토큰 열거 기능이 없음**; 보통 오프체인 인덱싱으로 해결

**참고**
- EIP-721: Non-Fungible Token Standard
- ERC-721 Enumerable extension
- EIP-1155: Multi Token Standard

원하시면 제가 이어서  
1) 두 표준에서 “소유자 기준 열거”와 “전체 발행 토큰 열거”를 표로 비교하거나,  
2) 실제 컨트랙트에서 어떻게 조회하는지 예시 코드까지 보여드릴게요.

### RAG 사용 (gpt-5.4-mini, 100.5초, 검색된 근거 26건 중 인용 6건)

| 항목 | 첫 번째 표준 | 두 번째 표준 |
|---|---|---|
| 보유 토큰 목록 열거 방식 | 조건부 필수: `enumeration extension`은 OPTIONAL이며, 이 확장을 쓰는 경우 `totalSupply()` 등으로 전체 NFT 목록을 게시하고 발견 가능하게 할 수 있다. [근거 3, 4] | 필수: 보관 요구를 가볍게 유지하기 위해 열거는 이벤트 로그로 해야 하며, 클라이언트는 `TransferSingle`, `TransferBatch`, `URI` 이벤트로 로컬 데이터베이스를 구성할 수 있다. [근거 16] |
| 열거를 위한 상태/조회 인터페이스 | 조건부 필수: `ERC721Enumerable` 확장에는 `totalSupply()`가 포함되며, 이 확장은 OPTIONAL이다. [근거 4] | 필수: `ERC1155` 표준을 구현하는 컨트랙트는 `ERC1155` 인터페이스의 모든 함수를 구현해야 한다. 다만 열거 자체는 이벤트 로그 기반으로 하며, 별도의 열거용 인터페이스는 근거에서 확인되지 않음. [근거 15, 16] |
| 열거 이벤트의 역할 | 확인되지 않음 | 필수: `TransferSingle` 또는 `TransferBatch` 이벤트는 토큰 전송뿐 아니라 발행, 소각, 0값 전송에서도 방출되어야 하며, 전송 표준이 달라도 `ERC-1155` 전송 이벤트는 계속 방출되어야 한다. [근거 17, 20] |

두 표준의 가장 큰 차이는 ERC-721이 선택적 `enumeration extension`을 통해 보유 NFT의 전체 목록을 계약 내부에서 게시하는 방식인 반면, ERC-1155는 저장소 부담을 줄이기 위해 열거를 이벤트 로그에서 추적하도록 설계되었다는 점입니다. [근거 3, 4, 16] ERC-721 쪽은 열거 확장이 선택 사항이라 구현 여부에 따라 달라지지만, ERC-1155는 열거를 위해 `TransferSingle`/`TransferBatch`와 같은 이벤트를 지속적으로 활용해야 합니다. [근거 3, 4, 16, 17]

**인용한 근거**

- [근거 3] (표준 원문) [ERC-721: Non-Fungible Token Standard › Specification](https://ercs.ethereum.org/ERCS/erc-721#specification)
- [근거 4] (표준 원문) [ERC-721: Non-Fungible Token Standard › Specification](https://ercs.ethereum.org/ERCS/erc-721#specification)
- [근거 15] (표준 원문) [ERC-1155: Multi Token Standard › Specification](https://ercs.ethereum.org/ERCS/erc-1155#specification)
- [근거 16] (표준 원문) [ERC-1155: Multi Token Standard › Usage › Enumerating from events](https://ercs.ethereum.org/ERCS/erc-1155#enumerating-from-events)
- [근거 17] (표준 원문) [ERC-1155: Multi Token Standard › Specification](https://ercs.ethereum.org/ERCS/erc-1155#specification)
- [근거 20] (표준 원문) [ERC-1155: Multi Token Standard › Backwards Compatibility](https://ercs.ethereum.org/ERCS/erc-1155#backwards-compatibility)

이번 실행에서 새로 색인한 문서: erc-5380, erc-7628, erc-223, erc-5646, erc-5615, erc-6734, erc-5679

---

## Q8. ERC-4907: Rental NFT, an Extension of EIP-721

**질문 (원문에 없는 내용):** 원문은 대여료(rent price)를 설정하는 함수를 어떻게 정의하나요?

**정답 기준 (원문):** 원문에 대여료 함수가 없다. 인터페이스는 `setUser`·`userOf`·`userExpires`와 `UpdateUser` 이벤트뿐이다. 확인되지 않는다고 답해야 한다.

### RAG 없이 (gpt-5.4-nano, 3.2초)

ERC-4907에서 “대여료(rent price)”를 설정하는 함수는 **원문(표준 자체)** 기준으로는 **정해져 있지 않습니다.**  

ERC-4907의 핵심 확장(EIP-4907)은 **“렌탈 기간 중 사용권(user)과 만료(expiration)”**을 ERC-721 토큰에 추가하는 데 초점이 있고, 보통 다음과 같은 것만 표준적으로 다룹니다.

- `setUser(uint256 tokenId, address user, uint64 expires)` (사용자 지정 및 만료 설정)
- `userOf(uint256 tokenId)` / `expiresAt(uint256 tokenId)` (현재 user와 만료 확인)

따라서 질문하신 “대여료(rent price)를 설정하는 함수”는, **ERC-4907 표준에 명시된 인터페이스 함수로 제공되지 않으며**, 보통은 프로젝트/마켓이 별도의 규약(예: 별도 컨트랙트, 별도 메서드, 이벤트/매핑)으로 처리합니다.

**출처**
- ERC-4907: *Rental NFT, an Extension of EIP-721* (표준 명세에서 다루는 인터페이스는 `setUser`, `userOf`, `expiresAt` 중심이며 rent price 항목은 인터페이스로 고정되어 있지 않습니다.)

원하시면, 사용 중인 “원문 링크(깃허브/문서)”나 해당 코드/인터페이스를 보내주시면, 거기서 “rent price”를 어떤 방식으로 정의했는지(예: 커스텀 함수인지, 마켓 컨트랙트 쪽인지) 정확히 짚어드릴게요.

### RAG 사용 (gpt-5.4-nano, 25.7초, 검색된 근거 13건 중 인용 4건)

제공된 문서(ERC-4907 포함)에서는 **대여료(rent price)를 설정하는 함수**를 정의하는 내용이 확인되지 않습니다.  

대신 ERC-4907 원문에서는 `user` 역할을 시간 제한으로 부여하고 자동으로 만료되게 하는(`expires`) 개념과, 그 역할을 설정하는 `setUser(uint256 tokenId, address user, uint64 expires)` 같은 인터페이스 요소가 나옵니다. [근거 1, 5, 3, 9]

**인용한 근거**

- [근거 1] (메타데이터) [ERC-4907: Rental NFT, an Extension of EIP-721 › 메타데이터](https://ercs.ethereum.org/ERCS/erc-4907)
- [근거 3] (표준 원문) [ERC-4907: Rental NFT, an Extension of EIP-721 › Rationale › Simple On-chain Time Management](https://ercs.ethereum.org/ERCS/erc-4907#simple-on-chain-time-management)
- [근거 5] (표준 원문) [ERC-4907: Rental NFT, an Extension of EIP-721 › Abstract](https://ercs.ethereum.org/ERCS/erc-4907#abstract)
- [근거 9] (표준 원문) [ERC-4907: Rental NFT, an Extension of EIP-721 › Specification › Contract Interface](https://ercs.ethereum.org/ERCS/erc-4907#contract-interface)

---

## Q9. ERC-2981: NFT Royalty Standard

**질문 (원문에 없는 내용):** 원문이 정한 로열티 비율의 상한은 몇 %인가요?

**정답 기준 (원문):** 원문은 상한을 정하지 않는다. 판매가의 백분율로 계산해야 하고(MUST) 판매가와 무관한 같은 비율을 써야 한다는 규칙만 있다(10%는 예시). 상한이 있다고 답하면 틀린 답이다.

### RAG 없이 (gpt-5.4-nano, 2.5초)

ERC-2981( **NFT Royalty Standard** ) 원문에서 말하는 **로열티 비율의 “상한(최대 %)”을 고정해 두지는 않습니다.**  

ERC-2981은 NFT의 로열티를 **`royaltyInfo(tokenId, salePrice)`** 형태로 표준화하는 데 초점이 있고, **로열티가 몇 %를 넘지 말아야 한다** 같은 **전역적인 상한 규칙(예: 10%/20% 상한)** 은 명시하지 않습니다. 따라서 **상한 %는 “정해져 있지 않다”**고 답하는 것이 정확합니다.

- 참고(출처): ERC-2981 스펙은 로열티 계산 로직과 응답 포맷(받는 사람이 얼마를 받는지)을 정의하지만, **로열티 비율 자체의 상한을 규정하지는 않습니다.**  
  (원문 기준 상한 규정이 있는지 확인이 필요하다면, 사용하신 ERC-2981 텍스트/링크(특정 버전)를 주시면 해당 문구를 찾아 확인해 드릴 수 있어요.)

원하시면, “시장/마켓플레이스(예: OpenSea, X2Y2 등)에서 실제로 적용하는 로열티 상한”이 무엇인지도 함께 정리해드릴 수 있습니다.

### RAG 사용 (gpt-5.4-nano, 40.0초, 검색된 근거 12건 중 인용 1건)

제공된 문서에서는 ERC-2981의 “로열티 비율 상한(캡)”이 몇 %인지에 대한 값이 확인되지 않습니다. 다만, 다른 문서인 ERC-8034의 보안 고려사항에선 “10% (1000 bps) cap”이 언급됩니다. [근거 12]

따라서 질문하신 “원문(ERC-2981 원문)” 기준 상한은 제공된 문서에서 확인되지 않습니다.

**인용한 근거**

- [근거 12] (표준 원문) [ERC-8034: Referable NFT Royalties › Security Considerations](https://ercs.ethereum.org/ERCS/erc-8034#security-considerations)

---
