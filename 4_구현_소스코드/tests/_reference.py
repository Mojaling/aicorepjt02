"""검증 스크립트가 함께 쓰는 정답 근거. 사람이 원문을 확인한 docs/요구사항_기준표.md 를 원문 문장 패턴으로 옮긴 것이다."""

# 기준표 항목, ERC-721 근거 문장, ERC-1155 근거 문장 (None = 원문에 해당 기능 없음)
ROWS = [
    ("기본 인터페이스", r"must implement the `ERC721` and `ERC165` interfaces",
     r"MUST implement all of the functions in the `ERC1155` interface"),
    ("ERC-165", r"must implement the `ERC721` and `ERC165` interfaces", r"MUST implement the ERC-165 `supportsInterface`"),
    ("메타데이터 URI", r"metadata extension\*\* is OPTIONAL", r"optional `ERC1155Metadata_URI`"),
    ("일괄 전송", None, r"safeBatchTransferFrom"),
    ("받는 쪽 컨트랙트", r"MUST implement the \*\*wallet interface\*\*",
     r"MUST implement all of the functions in the `ERC1155TokenReceiver`"),
    ("열거", r"enumeration extension\*\* is OPTIONAL", r"must be done using event logs"),
]
