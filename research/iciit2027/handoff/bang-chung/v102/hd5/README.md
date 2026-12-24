# Mục 06 · HD5: chọn việc tiếp theo có giúp gì không

> **Chưa dùng các số dưới đây cho bài báo.** `do_chon_viec.py` có cùng hai lỗi vừa sửa ở [phép so với kienquang](../ss/README.md): mô hình bỏ thừa nhóm 0 khi học, và bộ gác đã học trên các hồ sơ đang đo. Cần sửa rồi đo lại.

Người đọc: phiên kiểm độc lập và chủ dự án. Công cụ: [do_chon_viec.py](do_chon_viec.py). Kết quả: [ket_qua.json](ket_qua.json), mã đóng băng `1fbeba19…`.

    python -B -X utf8 research/iciit2027/handoff/bang-chung/v102/hd5/do_chon_viec.py --seeds 3 --workers 8 --out <tệp mới>

**Kết luận**

- **Với người xem được mọi phần**, bộ chọn có chi phí khép nhiều nghĩa vụ hơn hẳn mẫu cố định và bộ chọn hiện tại ở cùng ngân sách.
- **Nó gần như không hơn cách đơn giản "nhiều nghĩa vụ nhất"**: không khác rõ ở ngân sách 2 và 4, hơn khoảng 0,02 ở ngân sách 8. Phần lớn lợi ích đến từ việc xếp theo số nghĩa vụ và gộp yêu cầu, không đến từ việc tính chi phí.
- **Với người bị giới hạn quyền, nó kém hơn** ở ngân sách 4 và 8: thua cả bộ chọn hiện tại lẫn mẫu cố định. Đây là kết quả bất lợi chính.
- Nó để lại **nhiều hồ sơ còn mở hơn** ở ngân sách 4 khi xem được mọi phần, vì nó rải việc ra nhiều hồ sơ thay vì khép từng hồ sơ.
- Không giới hạn ngân sách thì mọi cách gần như bằng nhau.

Tất cả là **giả lập**. Câu trả lời lấy từ log sạch, chi phí là đơn vị giả định. Không số nào ở đây là thời gian tiết kiệm của người thật.

## Cách đo

125 hồ sơ dev, hai kiểu lỗi, ba lần làm hỏng mỗi kiểu, hai loại người xem. Mọi cách bắt đầu từ cùng log hỏng, cùng quyền, quy tắc, chi phí, ngân sách và nguồn trả lời. Bộ chọn không đọc log sạch hay nhãn. "Đúng" nghĩa là trùng SQL trên log sạch, một mốc kỹ thuật chứ không phải kết luận pháp lý. CONFIRM trả về chính kết luận của log sạch, nên đúng theo cách dựng: phép đo này không nói gì về việc người thật trả lời sai.

Một "lượt mở" là một phép kiểm của một hồ sơ chưa có kết luận lúc đầu và có nhãn. Ba lần làm hỏng cộng lại. Với người bị giới hạn quyền, hồ sơ được chuyển sẽ do một kiểm toán **giả lập** làm tiếp bằng phần ngân sách còn lại.

## Nghĩa vụ khép đúng ở cùng ngân sách

Mỗi ô: tỷ lệ khép đúng trên số mở lúc đầu, trong ngoặc là chi phí cho mỗi nghĩa vụ đúng. Ngân sách tính bằng đơn vị cho mỗi hồ sơ. Người xem được mọi phần dùng chung một quỹ cho 25 hồ sơ; người bị giới hạn có quỹ riêng cho từng hồ sơ, nên không so hai nhóm người xem với nhau.

**Người xem được mọi phần, lỗi lẻ.** Mẫu số: 2560 lượt mở lúc đầu.

| Cách | 2 mỗi hồ sơ | 4 mỗi hồ sơ | 8 mỗi hồ sơ | không giới hạn |
|---|---:|---:|---:|---:|
| mẫu cố định | 0,155 (1,89) | 0,343 (1,71) | 0,704 (1,66) | 0,981 (1,65) |
| bộ chọn hiện tại | 0,178 (1,64) | 0,376 (1,55) | 0,759 (1,53) | 0,981 (1,53) |
| nhiều nghĩa vụ nhất | 0,382 (0,76) | 0,551 (1,06) | 0,814 (1,43) | 0,991 (1,55) |
| có chi phí | 0,375 (0,77) | 0,543 (1,07) | 0,833 (1,40) | 0,991 (1,55) |
| có chi phí, không gộp | 0,178 (1,64) | 0,410 (1,43) | 0,798 (1,46) | 0,991 (1,65) |
| có chi phí, không dùng chung chính sách | 0,408 (0,71) | 0,531 (1,10) | 0,676 (1,73) | 0,991 (1,91) |
| có chi phí, không xếp hạng | 0,214 (1,36) | 0,397 (1,47) | 0,739 (1,58) | 0,991 (1,61) |

**Người xem được mọi phần, mất cả cụm.** Mẫu số: 2963 lượt mở lúc đầu.

| Cách | 2 mỗi hồ sơ | 4 mỗi hồ sơ | 8 mỗi hồ sơ | không giới hạn |
|---|---:|---:|---:|---:|
| mẫu cố định | 0,139 (1,81) | 0,293 (1,73) | 0,633 (1,59) | 0,991 (1,56) |
| bộ chọn hiện tại | 0,153 (1,64) | 0,312 (1,61) | 0,667 (1,51) | 0,991 (1,47) |
| nhiều nghĩa vụ nhất | 0,339 (0,74) | 0,553 (0,91) | 0,773 (1,30) | 0,996 (1,49) |
| có chi phí | 0,323 (0,77) | 0,552 (0,91) | 0,794 (1,27) | 0,996 (1,45) |
| có chi phí, không gộp | 0,155 (1,63) | 0,363 (1,39) | 0,756 (1,34) | 0,996 (1,56) |
| có chi phí, không dùng chung chính sách | 0,371 (0,67) | 0,566 (0,89) | 0,688 (1,46) | 0,996 (1,75) |
| có chi phí, không xếp hạng | 0,209 (1,20) | 0,393 (1,28) | 0,688 (1,46) | 0,996 (1,54) |

**Người bị giới hạn quyền, lỗi lẻ.** Mẫu số: 5683 lượt mở lúc đầu.

| Cách | 2 mỗi hồ sơ | 4 mỗi hồ sơ | 8 mỗi hồ sơ | không giới hạn |
|---|---:|---:|---:|---:|
| mẫu cố định | 0,071 (1,70) | 0,196 (1,05) | 0,482 (1,07) | 0,987 (1,90) |
| bộ chọn hiện tại | 0,072 (1,66) | 0,266 (0,77) | 0,521 (0,99) | 0,987 (1,87) |
| nhiều nghĩa vụ nhất | 0,072 (1,67) | 0,266 (0,77) | 0,521 (0,99) | 0,992 (1,88) |
| có chi phí | 0,074 (1,60) | 0,154 (1,42) | 0,421 (1,15) | 0,992 (1,88) |
| có chi phí, không gộp | 0,071 (1,71) | 0,125 (1,77) | 0,263 (1,87) | 0,992 (1,89) |
| có chi phí, không dùng chung chính sách | 0,062 (1,91) | 0,149 (1,58) | 0,385 (1,25) | 0,992 (1,99) |
| có chi phí, không xếp hạng | 0,062 (1,91) | 0,094 (2,18) | 0,258 (2,00) | 0,992 (1,89) |

**Người bị giới hạn quyền, mất cả cụm.** Mẫu số: 5640 lượt mở lúc đầu.

| Cách | 2 mỗi hồ sơ | 4 mỗi hồ sơ | 8 mỗi hồ sơ | không giới hạn |
|---|---:|---:|---:|---:|
| mẫu cố định | 0,081 (1,51) | 0,169 (1,25) | 0,446 (1,16) | 0,990 (1,96) |
| bộ chọn hiện tại | 0,078 (1,51) | 0,235 (0,86) | 0,485 (1,07) | 0,991 (1,93) |
| nhiều nghĩa vụ nhất | 0,078 (1,51) | 0,235 (0,86) | 0,485 (1,07) | 0,993 (1,94) |
| có chi phí | 0,080 (1,47) | 0,146 (1,43) | 0,409 (1,19) | 0,993 (1,92) |
| có chi phí, không gộp | 0,081 (1,51) | 0,128 (1,68) | 0,264 (1,88) | 0,993 (1,95) |
| có chi phí, không dùng chung chính sách | 0,066 (1,77) | 0,140 (1,62) | 0,372 (1,29) | 0,993 (2,03) |
| có chi phí, không xếp hạng | 0,068 (1,72) | 0,092 (2,20) | 0,235 (2,20) | 0,993 (1,96) |

## Bộ chọn có chi phí trừ từng cách khác

Chênh lệch của tỷ lệ khép đúng, trong ngoặc là khoảng 95% lấy mẫu lại theo 125 hồ sơ. Khoảng này chưa tính việc các hồ sơ trong một nhóm chung quỹ, và chưa hiệu chỉnh cho nhiều phép so.

| Người xem | Lỗi | So với | 2 | 4 | 8 |
|---|---|---|---:|---:|---:|
| xem được mọi phần | lỗi lẻ | mẫu cố định | +0,220 (+0,147; +0,288) | +0,201 (+0,115; +0,284) | +0,130 (+0,053; +0,211) |
| xem được mọi phần | lỗi lẻ | bộ chọn hiện tại | +0,197 (+0,121; +0,265) | +0,168 (+0,078; +0,252) | +0,074 (+0,003; +0,156) |
| xem được mọi phần | lỗi lẻ | nhiều nghĩa vụ nhất | −0,006 (−0,026; +0,012) | −0,007 (−0,026; +0,011) | +0,020 (+0,003; +0,036) |
| xem được mọi phần | lỗi lẻ | có chi phí, không gộp | +0,197 (+0,139; +0,252) | +0,134 (+0,081; +0,187) | +0,035 (+0,021; +0,050) |
| xem được mọi phần | lỗi lẻ | có chi phí, không dùng chung chính sách | −0,032 (−0,044; −0,021) | +0,013 (−0,002; +0,026) | +0,157 (+0,134; +0,182) |
| xem được mọi phần | lỗi lẻ | có chi phí, không xếp hạng | +0,161 (+0,107; +0,213) | +0,146 (+0,087; +0,200) | +0,094 (+0,047; +0,139) |
| xem được mọi phần | mất cả cụm | mẫu cố định | +0,184 (+0,111; +0,254) | +0,260 (+0,169; +0,344) | +0,161 (+0,077; +0,241) |
| xem được mọi phần | mất cả cụm | bộ chọn hiện tại | +0,171 (+0,095; +0,241) | +0,241 (+0,148; +0,325) | +0,128 (+0,044; +0,208) |
| xem được mọi phần | mất cả cụm | nhiều nghĩa vụ nhất | −0,016 (−0,055; +0,025) | 0,000 (−0,024; +0,024) | +0,021 (+0,009; +0,034) |
| xem được mọi phần | mất cả cụm | có chi phí, không gộp | +0,169 (+0,104; +0,231) | +0,190 (+0,117; +0,261) | +0,038 (+0,017; +0,061) |
| xem được mọi phần | mất cả cụm | có chi phí, không dùng chung chính sách | −0,048 (−0,067; −0,030) | −0,013 (−0,026; −0,003) | +0,106 (+0,091; +0,123) |
| xem được mọi phần | mất cả cụm | có chi phí, không xếp hạng | +0,114 (+0,058; +0,168) | +0,160 (+0,108; +0,210) | +0,106 (+0,065; +0,148) |
| bị giới hạn quyền | lỗi lẻ | mẫu cố định | +0,004 (−0,002; +0,009) | −0,041 (−0,060; −0,022) | −0,061 (−0,087; −0,032) |
| bị giới hạn quyền | lỗi lẻ | bộ chọn hiện tại | +0,003 (+0,001; +0,005) | −0,111 (−0,129; −0,095) | −0,100 (−0,120; −0,079) |
| bị giới hạn quyền | lỗi lẻ | nhiều nghĩa vụ nhất | +0,003 (+0,001; +0,005) | −0,111 (−0,129; −0,095) | −0,100 (−0,120; −0,079) |
| bị giới hạn quyền | lỗi lẻ | có chi phí, không gộp | +0,004 (−0,001; +0,010) | +0,029 (+0,017; +0,043) | +0,158 (+0,136; +0,182) |
| bị giới hạn quyền | lỗi lẻ | có chi phí, không dùng chung chính sách | +0,012 (+0,008; +0,016) | +0,005 (+0,003; +0,008) | +0,036 (+0,023; +0,050) |
| bị giới hạn quyền | lỗi lẻ | có chi phí, không xếp hạng | +0,012 (+0,007; +0,017) | +0,060 (+0,039; +0,080) | +0,163 (+0,132; +0,195) |
| bị giới hạn quyền | mất cả cụm | mẫu cố định | −0,001 (−0,006; +0,005) | −0,023 (−0,040; −0,006) | −0,037 (−0,062; −0,011) |
| bị giới hạn quyền | mất cả cụm | bộ chọn hiện tại | +0,002 (+0,001; +0,004) | −0,088 (−0,108; −0,069) | −0,076 (−0,095; −0,058) |
| bị giới hạn quyền | mất cả cụm | nhiều nghĩa vụ nhất | +0,002 (+0,001; +0,004) | −0,088 (−0,108; −0,069) | −0,076 (−0,095; −0,058) |
| bị giới hạn quyền | mất cả cụm | có chi phí, không gộp | −0,001 (−0,006; +0,005) | +0,018 (+0,009; +0,029) | +0,145 (+0,121; +0,168) |
| bị giới hạn quyền | mất cả cụm | có chi phí, không dùng chung chính sách | +0,013 (+0,009; +0,018) | +0,006 (+0,004; +0,009) | +0,037 (+0,025; +0,048) |
| bị giới hạn quyền | mất cả cụm | có chi phí, không xếp hạng | +0,012 (+0,005; +0,019) | +0,055 (+0,035; +0,075) | +0,174 (+0,144; +0,204) |

## Tắt từng phần

- **Gộp yêu cầu:** tắt đi thì kém hơn ở ngân sách 4 và 8, cả hai loại người xem. Đây là phần có tác dụng rõ nhất cùng với xếp hạng.
- **Xếp hạng:** tắt đi thì kém hơn ở cả ba mức ngân sách.
- **Dùng chung câu chính sách:** không nhất quán. Khi xem được mọi phần, tắt đi lại **tốt hơn** ở ngân sách 2 (và ở ngân sách 4 với kiểu mất cả cụm), rồi kém hơn ở ngân sách 8. Lý do có thể là câu chính sách trở nên đắt nên bị dời lại sau. Bản tắt này tính giá cho mọi hồ sơ đang chờ cùng một lúc và không cho mua lẻ, nên làm lợi ích của dùng chung trông lớn hơn thực tế khi ngân sách ít.

## Chỉ việc đầu tiên

Tỷ lệ khép đúng sau đúng một yêu cầu cho mỗi quỹ. Các yêu cầu có giá khác nhau, nên đây không phải so ở cùng chi phí.

| Người xem | Lỗi | mẫu cố định | bộ chọn hiện tại | nhiều nghĩa vụ nhất | có chi phí |
|---|---|---:|---:|---:|---:|
| xem được mọi phần | lỗi lẻ | 0,004 | 0,004 | 0,006 | 0,004 |
| xem được mọi phần | mất cả cụm | 0,005 | 0,009 | 0,011 | 0,003 |
| bị giới hạn quyền | lỗi lẻ | 0,010 | 0,016 | 0,016 | 0,079 |
| bị giới hạn quyền | mất cả cụm | 0,021 | 0,013 | 0,013 | 0,097 |

## HD2 · Độ nhạy theo chi phí giả định

Người xem được mọi phần, ngân sách 8. "Mở tài liệu đắt", "kiểm nội dung đắt" và "chuyển và hỏi đắt" nâng loại chi phí đó lên 5 đơn vị.

| Lỗi | Chi phí giả định | mẫu cố định | bộ chọn hiện tại | nhiều nghĩa vụ nhất | có chi phí | có chi phí trừ nhiều nghĩa vụ nhất |
|---|---|---:|---:|---:|---:|---:|
| lỗi lẻ | đơn vị | 0,704 | 0,759 | 0,814 | 0,833 | +0,020 (+0,003; +0,036) |
| lỗi lẻ | mở tài liệu đắt | 0,413 | 0,450 | 0,730 | 0,731 | +0,001 (−0,012; +0,013) |
| lỗi lẻ | kiểm nội dung đắt | 0,212 | 0,235 | 0,427 | 0,436 | +0,010 (−0,015; +0,032) |
| lỗi lẻ | chuyển và hỏi đắt | 0,629 | 0,680 | 0,757 | 0,780 | +0,023 (+0,006; +0,041) |
| mất cả cụm | đơn vị | 0,633 | 0,667 | 0,773 | 0,794 | +0,021 (+0,009; +0,034) |
| mất cả cụm | mở tài liệu đắt | 0,367 | 0,389 | 0,734 | 0,751 | +0,017 (+0,004; +0,030) |
| mất cả cụm | kiểm nội dung đắt | 0,190 | 0,193 | 0,388 | 0,389 | +0,001 (−0,034; +0,040) |
| mất cả cụm | chuyển và hỏi đắt | 0,557 | 0,588 | 0,729 | 0,753 | +0,023 (+0,008; +0,037) |

Thứ tự giữa bốn cách giữ nguyên ở cả bốn cấu hình. Khoảng cách tới "nhiều nghĩa vụ nhất" không vượt 0,03 ở cấu hình nào. **Chưa đo độ nhạy cho người bị giới hạn quyền**, là nơi bộ chọn đang thua.

## Các số khác, ngân sách 4

| Người xem | Lỗi | Cách | hỏi riêng | hỏi chung | chuyển | giải quyết đúng | giải quyết sai | kết luận mới không có yêu cầu nào cho nó | báo sai | bỏ sót | hồ sơ còn mở |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| xem được mọi phần | lỗi lẻ | mẫu cố định | 673 | 77 | 0 | 877 | 1 | 380 | 0 | 4 | 258 |
| xem được mọi phần | lỗi lẻ | bộ chọn hiện tại | 641 | 78 | 0 | 962 | 1 | 46 | 0 | 4 | 247 |
| xem được mọi phần | lỗi lẻ | nhiều nghĩa vụ nhất | 621 | 83 | 0 | 1410 | 3 | 85 | 0 | 4 | 370 |
| xem được mọi phần | lỗi lẻ | có chi phí | 617 | 83 | 0 | 1391 | 5 | 91 | 0 | 7 | 367 |
| xem được mọi phần | lỗi lẻ | có chi phí, không gộp | 667 | 83 | 0 | 1049 | 6 | 593 | 0 | 8 | 372 |
| xem được mọi phần | lỗi lẻ | có chi phí, không dùng chung chính sách | 564 | 30 | 0 | 1359 | 5 | 93 | 0 | 7 | 370 |
| xem được mọi phần | lỗi lẻ | có chi phí, không xếp hạng | 693 | 28 | 0 | 1016 | 1 | 68 | 0 | 6 | 356 |
| xem được mọi phần | mất cả cụm | mẫu cố định | 678 | 70 | 0 | 867 | 2 | 420 | 0 | 3 | 270 |
| xem được mọi phần | mất cả cụm | bộ chọn hiện tại | 615 | 75 | 0 | 923 | 2 | 85 | 0 | 3 | 263 |
| xem được mọi phần | mất cả cụm | nhiều nghĩa vụ nhất | 574 | 78 | 0 | 1638 | 2 | 180 | 0 | 3 | 371 |
| xem được mọi phần | mất cả cụm | có chi phí | 581 | 82 | 0 | 1637 | 8 | 291 | 0 | 5 | 373 |
| xem được mọi phần | mất cả cụm | có chi phí, không gộp | 665 | 83 | 0 | 1075 | 2 | 681 | 0 | 3 | 371 |
| xem được mọi phần | mất cả cụm | có chi phí, không dùng chung chính sách | 592 | 22 | 0 | 1677 | 8 | 293 | 0 | 5 | 373 |
| xem được mọi phần | mất cả cụm | có chi phí, không xếp hạng | 688 | 9 | 0 | 1164 | 1 | 195 | 0 | 3 | 365 |
| bị giới hạn quyền | lỗi lẻ | mẫu cố định | 417 | 8 | 323 | 1112 | 0 | 764 | 0 | 3 | 375 |
| bị giới hạn quyền | lỗi lẻ | bộ chọn hiện tại | 409 | 5 | 328 | 1509 | 4 | 0 | 0 | 3 | 375 |
| bị giới hạn quyền | lỗi lẻ | nhiều nghĩa vụ nhất | 409 | 5 | 328 | 1509 | 4 | 0 | 0 | 3 | 375 |
| bị giới hạn quyền | lỗi lẻ | có chi phí | 570 | 26 | 38 | 877 | 3 | 8 | 0 | 3 | 375 |
| bị giới hạn quyền | lỗi lẻ | có chi phí, không gộp | 586 | 26 | 33 | 710 | 1 | 297 | 0 | 3 | 375 |
| bị giới hạn quyền | lỗi lẻ | có chi phí, không dùng chung chính sách | 525 | 118 | 38 | 847 | 3 | 8 | 0 | 3 | 375 |
| bị giới hạn quyền | lỗi lẻ | có chi phí, không xếp hạng | 423 | 8 | 306 | 536 | 0 | 1 | 0 | 3 | 375 |
| bị giới hạn quyền | mất cả cụm | mẫu cố định | 443 | 12 | 282 | 954 | 1 | 612 | 0 | 2 | 371 |
| bị giới hạn quyền | mất cả cụm | bộ chọn hiện tại | 385 | 8 | 337 | 1323 | 0 | 3 | 0 | 2 | 371 |
| bị giới hạn quyền | mất cả cụm | nhiều nghĩa vụ nhất | 385 | 8 | 337 | 1323 | 0 | 3 | 0 | 2 | 371 |
| bị giới hạn quyền | mất cả cụm | có chi phí | 538 | 23 | 28 | 826 | 3 | 33 | 0 | 4 | 371 |
| bị giới hạn quyền | mất cả cụm | có chi phí, không gộp | 571 | 23 | 27 | 722 | 2 | 297 | 0 | 3 | 371 |
| bị giới hạn quyền | mất cả cụm | có chi phí, không dùng chung chính sách | 496 | 114 | 28 | 791 | 3 | 31 | 0 | 4 | 371 |
| bị giới hạn quyền | mất cả cụm | có chi phí, không xếp hạng | 405 | 5 | 314 | 517 | 2 | 6 | 0 | 3 | 371 |

- "Kết luận mới không có yêu cầu nào cho nó" là **trần trên** của kết luận thiếu căn cứ: bản ghi lấy về cho phép kiểm khác có thể đã đủ làm căn cứ.
- "Bỏ sót" chỉ đếm vi phạm bị kết luận là đạt, không đếm vi phạm còn bỏ ngỏ.

## Vì sao thua khi bị giới hạn quyền

Ở ngân sách 4, bộ chọn có chi phí chuyển hồ sơ 38 lần, còn bộ chọn hiện tại chuyển 328 lần (lỗi lẻ). Việc chuyển không tự khép nghĩa vụ nào, nên cách xếp chỉ nhìn một bước cho nó điểm thấp và tiêu ngân sách vào việc khác trước. Đây là giải thích khớp với số đếm, **chưa được kiểm bằng thí nghiệm riêng**. Không chỉnh bộ chọn theo kết quả này: chỉnh rồi đo lại trên cùng 125 hồ sơ là khớp vào dữ liệu đã xem.

## Lần chạy bỏ

Lượt đầu bị dừng giữa chừng, không có kết quả: khoảng tin cậy tính sai đơn vị, hai bản tắt bị gắn sai tên, và mã đổi trong lúc chạy.
