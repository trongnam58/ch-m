# Duyệt gold tập Đức — từ `CAP_ITEM_CANDIDATES_claude.txt`

Sinh bởi `scripts/build_cap_gold.py`. Cột **Gold (AST)** là cách máy hiểu ký hiệu của người gán —
kiểm tra từng dòng có đúng ý người gán không, rồi chạy lại với `--approve "<tên>"`.

| Loại | Số khoản |
|---|---|
| Có ràng buộc | 9 |
| Bẫy (BASELESS) | 243 |
| Không chắc — chưa chấm | 3 |
| LỖI — sửa phiếu | 0 |
| Chưa điền | 0 |
| Trong đó Tier 4 | 3 |
| Khoản cần rà cảnh báo | 6 |

| Khoản | Đợt | Loại | Tier 4 | Gold (AST, dòng .decl) | Lỗi / cảnh báo |
|---|---|---|---|---|---|
| DE-InVeKoSV:§1(1) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§1(2) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§2(1) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§2(2) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§2(3) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§2(4) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§3(1) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§3(2) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§3(3) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§4(1) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§4(2) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§4(3) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§5 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§6(1) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§6(2) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§6(3) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§7(1) | 1 | Có ràng buộc | Có | `Absence[Payment application / Application / mail income] \| A.date > year-05-15 \| \| ` |  |
| DE-InVeKoSV:§7(2) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§7(3)@2015 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§7(4)@2015 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§7(5) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§7(3)@2016 | 1 | Có ràng buộc |  | `Responded Existence[Payment application / Application / mail income, Geo parcel document / Declared / create] \|  \| \| ` |  |
| DE-InVeKoSV:§7(4)@2016-2017 | 1 | Không chắc — chưa chấm |  | — |  |
| DE-InVeKoSV:§8(1)@2015 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§8(2) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§8(1)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§9(1)@2015 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§9(2) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§9(3) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§9(4) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§9(5) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§9(6)@2015 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§9(1)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§9(1a)@2016 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§9(6)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§9(7)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§9(8)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§9(9)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§9(1a)@2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§10(1)@2015-2016 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§10(2)@2015-2016 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§10(3)@2015 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§10(3)@2016 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§10(1)@2017 | 1 | Có ràng buộc |  | `Responded Existence[Payment application / Application / mail income, Geo parcel document / Declared / create] \|  \| \| ` |  |
| DE-InVeKoSV:§10(2)@2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§10(3)@2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§10(4)@2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§11(1)@2015 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§11(2)@2015 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§11(3)@2015 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§11(4)@2015 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§11(1)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§11(2)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§11(3)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§11(4)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§11(5)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§11a(1)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§11a(2)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§11a(3)@2016-2017 | 1 | Không chắc — chưa chấm |  | — |  |
| DE-InVeKoSV:§11a(4)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§11a(5)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§11a(6)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§12 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§13 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§13a@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§14 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§15(1) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§15(2)@2015 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§15(2)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§16(1)@2015 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§16(2) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§16(1)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§17(1)@2015 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§17(2) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§17(1)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§18(1) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§18(2) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§19(1)@2015-2016 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§19(2) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§19(3) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§19(4) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§19(5) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§19(1)@2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§20 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§21(1) | 1 | Có ràng buộc |  | `Absence[Entitlement application / Main / mail valid] \| A.date > year-05-15 \| \| ` | Câu (3) Cần điều tham chiếu chưa điền → coi là Không (không Tier 4) |
| DE-InVeKoSV:§21(2) | 1 | Có ràng buộc |  | `Responded Existence[Entitlement application / Main / initialize, Payment application / Application / mail income] \|  \| \| ` | Câu (3) Cần điều tham chiếu chưa điền → coi là Không (không Tier 4) |
| DE-InVeKoSV:§21(3) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§21(4) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§21(5) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§21(6) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§21(7) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§21(8) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§21(9)@2015-2016 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§22 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§23(1) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§23(2) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§23(3)@2015-2016 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§23(4) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§23(5) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§23(3)@2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§23(3a)@2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§24(1) | 1 | Có ràng buộc |  | `Absence[Payment application / Application / mail income] \| A.date > year-05-15 and A.case:small farmer == True and A.case:year == 2015 \| \| ` | Câu (3) Cần điều tham chiếu chưa điền → coi là Không (không Tier 4) |
| DE-InVeKoSV:§24(2) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§24(3) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§24(4) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§25(1) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§25(2)@2015-2016 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§25(3) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§25(4) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§25(2)@2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§25a(1)@2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§25a(2)@2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§25a(3)@2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§25a(4)@2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§25a(5)@2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§25b(1)@2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§25b(2)@2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§25b(3)@2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§25b(4)@2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§25b(5)@2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§26(1) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§26(2) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§27 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§28(1) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§28(2) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§28(3) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§29 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§30(1) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§30(2) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§30(3) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§30(4) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§30(5) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§30(6) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§31(1) | 1 | Không chắc — chưa chấm |  | — |  |
| DE-InVeKoSV:§31(2) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§31(3) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§32(1) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§32(2) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§32(3) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§32(4) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§32(5) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§32(6) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§32(7) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§33 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§34 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§35@2015 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§35(1)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§35(2)@2016 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§35(3)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§35(4)@2016 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§35(5)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§35(6)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§35(2)@2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-InVeKoSV:§35(4)@2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§1 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§2(1) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§2(2) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§2(3) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§3 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§4 | 1 | Có ràng buộc | Có | `Absence[Payment application / Application / finish payment] \| A.case:area < 1.0 \| \| ` | 'Absence(Payment application / Application / finish payment) \| case:area < 1': BASELESS: [Diagnostic Mismatch]: Con số activation_val=1.0 bạn chọn không xuất hiện trong văn bản luật của điều khoản này (Không có mốc số học nào được quy định trong điều khoản này). Văn bản gốc không quy định ngưỡng số học này. |
| DE-DirektZahlDurchfV:§5(1) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§5(2) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§6 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§7(1) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§7(2) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§8(1) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§8(2) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§8(3) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§8a(1)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§8a(2)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§8a(3)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§9@2015 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§9@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§10(1) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§10(2) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§11 | 1 | Có ràng buộc |  | `Absence[Entitlement application / Main / initialize] \| A.case:area < 1.0 \| \| ` | Câu (3) Cần điều tham chiếu chưa điền → coi là Không (không Tier 4) |
| DE-DirektZahlDurchfV:§12(1) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§12(2) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§12(3) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§12a@2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§13(1) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§13(2) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§13(3) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§14 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§15 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§16(1) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§16(2) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§16(3) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§16(4) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§16(5) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§16a(1) | 1 | Có ràng buộc | Có | `Absence[Entitlement application / Main / initialize] \| A.case:area < 1.0 \| \| ` | 'Absence(Entitlement application / Main / initialize) \| case:area < 1': BASELESS: [Diagnostic Mismatch]: Con số activation_val=1.0 bạn chọn không xuất hiện trong văn bản luật của điều khoản này (Không có mốc số học nào được quy định trong điều khoản này). Văn bản gốc không quy định ngưỡng số học này. |
| DE-DirektZahlDurchfV:§16a(2) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§17(1) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§17(2) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§18 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§19(1) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§19(2) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§19(3) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§19a@2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§19b@2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§20(1) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§20(2) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§20(3) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§20(4) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§20a(1)@2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§20a(2)@2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§21@2015 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§21(1)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§21(2)@2016 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§21(2)@2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§21a@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§22@2015-2016 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§22@2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§23(1) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§23(2) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§24@2015 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§24(1)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§24(2)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§24(3)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§24a(1)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§24a(2)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§24b(1)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§24b(2)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§24b(3)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§24c(1)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§24c(2)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§24c(3)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§24d(1)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§24d(2)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§24d(3)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§24d(4)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§24e@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§25@2015 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§25(1)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§25(2)@2016-2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§26 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§27(1) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§27(2) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§28(1) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§28(2) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§28(3) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§28(4) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§29(1) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§29(2) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§30(1) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§30(2) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§31(1) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§31(2) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§31(3) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§32(1) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§32(2) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§32(3) | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§33 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§34@2017 | 1 | Bẫy (BASELESS) |  | — |  |
| DE-DirektZahlDurchfV:§35@2017 | 1 | Bẫy (BASELESS) |  | — |  |
