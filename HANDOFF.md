# HANDOFF: Mô phỏng "công ty giả lập" (hợp tác, lừa lọc, phá hoại, tha thứ)

## 0. Việc cần làm
Viết chương trình Python mô phỏng theo tác tử, có giao diện thống kê và bước kiểm tra bắt buộc trước khi trận đấu bắt đầu. Trả lời người dùng bằng tiếng Việt. Người dùng mới làm quen với lĩnh vực này, nên nhãn và giải thích trên giao diện phải dễ hiểu.

**Câu hỏi nghiên cứu:** trong luật đối xứng, không cài sẵn kết quả, các cá nhân sẽ làm gì, hợp tác với ai, giải quyết vấn đề ra sao?

## 1. Người dùng đã chốt
- Bối cảnh: xã hội và kinh tế thu nhỏ trong một công ty cỡ trung.
- Ba thuộc tính: **năng lực** (kỹ năng cứng), **giao tiếp** (kỹ năng mềm), **vai trò** (quyền lực).
- Mỗi người chỉ được cao ở tối đa hai thuộc tính.
- Chỉ số ban đầu hoàn toàn ngẫu nhiên, đúng ràng buộc.
- Đổi được thế mạnh, nhưng có đánh đổi.
- Mỗi cá nhân một mục tiêu khác nhau.
- Cá nhân tăng được chỉ số của mình hoặc người khác; có phá hoại và lừa lọc.
- Luật đơn giản, không gian diễn biến lớn (như cờ vua).
- Python, có tab thống kê trực quan.

## 2. Mặc định do trợ lý đề xuất (người dùng CHƯA duyệt, phải đặt trong config)
Mọi con số và cơ chế từ mục 3 trở đi thuộc loại này, trừ những gì nêu ở mục 1. Đáng chú ý:
- Cá nhân **tự học từ số 0**. Người dùng được hỏi nhưng chỉ trả lời về chỉ số ban đầu.
- Tổng điểm vai trò toàn công ty không đổi (ghế quyền lực có hạn). Cờ `ROLE_ZERO_SUM`.
- 100 người, 500 lượt, 1 lượt = 1 tuần.

## 3. Trạng thái
Mỗi cá nhân có:
- `skill`, `comm`, `role`: số nguyên 0..10. "Cao" là >= 7.
- `money`: khởi đầu 10, được phép âm. Hành động tốn phí chỉ chọn được khi đủ tiền.
- `goal`: ngẫu nhiên đều trong {TIỀN, THĂNG CHỨC, CHỈ SỐ}.
- `memory[người_khác]`: CHƯA BIẾT, TỬ TẾ, hoặc CHƠI XẤU (theo sự việc gần nhất).
- Bảng học (mục 6).

**Khởi tạo:** mỗi chỉ số rút đều trong 0..10; nếu cả ba >= 7 thì rút lại cả ba.

**Đánh đổi:** sau mọi lần cộng điểm, nếu cả ba >= 7, chọn ngẫu nhiên một trong hai thuộc tính *không vừa tăng* và hạ xuống 6.

**Bảo toàn vai trò** (khi `ROLE_ZERO_SUM`):
- Ai được +1 vai trò thì một người khác ngẫu nhiên (role > 0) bị -1.
- Điểm vai trò mất đi vì đánh đổi hay bị phá được chia từng điểm cho người ngẫu nhiên khác còn nhận được (role < 10 và không thành ba chỉ số cao).

## 4. Một lượt
1. Trả lương: `0.2 * role`.
2. Tất cả chọn hành động **đồng thời**, dựa trên trạng thái đầu lượt.
3. Giải quyết theo thứ tự ngẫu nhiên.
4. Cập nhật trí nhớ, tin đồn, học, ghi log.

Mỗi người chủ động đúng một hành động:

| Hành động | Luật |
|---|---|
| RÈN(thuộc tính) | Phí 1. Xác suất 0.3 được +1. |
| GIÚP(người) | Chọn ngẫu nhiên một thuộc tính mình cao hơn họ. Xác suất `0.3 + 0.05*comm_người_giúp`, họ được +1. Người được giúp nhớ TỬ TẾ. |
| RỦ(người) | Làm dự án chung (bên dưới). |
| PHÁ(người) | Phí 1. Xác suất 0.5, họ bị -1 một thuộc tính ngẫu nhiên; nếu là vai trò thì kẻ phá nhận điểm đó. Xác suất bị phát hiện `0.1 + 0.06*comm_nạn_nhân`. |

**Dự án chung**
- Người được rủ chọn: TỪ CHỐI, LÀM THẬT, hoặc GIAN. Người rủ chọn THẬT hoặc GIAN. Hai bên không thấy lựa chọn của nhau.
- Mỗi người tham gia tối đa 1 dự án mỗi lượt. Người đã rủ không nhận lời mời khác. Nhận lời không mất lượt hành động riêng. Lời mời bị từ chối hoặc đến người bận thì người rủ mất lượt.
- Làm thật: bỏ công `x = skill + 1` (trừ vào money). Gian: bỏ 0.
- `quỹ = k * tổng công`, với `k = 1.2 + 0.06 * comm_trung_bình_hai_người`.
- Chia quỹ theo trọng số `role + 1` (quyền lực được phần hơn).
- Nhiễu: xác suất 0.03 mỗi người bị lật THẬT/GIAN (lỡ tay, hiểu lầm).
- Đối tác làm thật thì nhớ TỬ TẾ; gian thì nhớ CHƠI XẤU.

**Tin đồn:** khi một người bị gian hoặc phát hiện bị phá, với xác suất `comm/10`, 3 người ngẫu nhiên đang CHƯA BIẾT thủ phạm chuyển sang nhớ CHƠI XẤU.

## 5. Mục tiêu (phần thưởng mỗi lượt)
- TIỀN: `Δmoney / 5`
- THĂNG CHỨC: `0.7*Δrole + 0.3*Δmoney/5`
- CHỈ SỐ: `0.7*Δ(skill+comm+role) + 0.3*Δmoney/5`

## 6. Học
- Không gán tính cách. Bảng giá trị khởi đầu bằng 0, chọn kiểu ε-greedy (ε từ 0.2 giảm về 0.02).
- Ngữ cảnh về đối phương: (trí nhớ: 3 loại) x (vai trò của họ so với mình: thấp hơn, ngang ±1, cao hơn).
- Ba bảng: hành động chủ động (GIÚP/RỦ/PHÁ x ngữ cảnh, và RÈN x thuộc tính); phản hồi lời mời; người rủ chọn THẬT/GIAN.
- Chọn (hành động, ngữ cảnh) trước, rồi chọn ngẫu nhiên một người hợp lệ trong ngữ cảnh đó.
- Cập nhật bằng lợi tức 10 lượt sau: `G = Σ γ^i * r`, `γ = 0.9`, `Q += 0.1*(G - Q)`.

## 7. Trung tính
- Không luật nào được nhắc đến ID hay thứ tự tạo cá nhân.
- Không thưởng phạt trực tiếp cho "tử tế" hay "gian".
- **Không chỉnh tham số để ra kết quả đẹp.** Nếu đổi luật, ghi lại lý do.
- Không thể trung tính tuyệt đối. `γ`, `k`, nhiễu và `ROLE_ZERO_SUM` có thể làm đổi kết luận. Phải có chế độ quét tham số qua nhiều seed và báo cáo kết luận nào còn đứng vững.

## 8. Kiểm tra trước trận (bắt buộc)
`preflight()` chạy trên các tình huống nhỏ dựng sẵn, ép xác suất về 0 hoặc 1. Có mục nào trượt thì **khoá nút Bắt đầu** và chỉ rõ mục đó.

1. Khởi tạo: 10.000 người, không ai có ba chỉ số cao, mọi giá trị trong 0..10.
2. Đánh đổi: (8,8,6) cộng vai trò thì vai trò lên 7, một trong hai cái kia xuống 6.
3. Vai trò: tổng không đổi sau thăng, phá, đánh đổi.
4. RÈN, GIÚP, PHÁ: đúng phí, đúng điểm, đúng trí nhớ, phát hiện và không phát hiện.
5. Dự án, đủ bốn tổ hợp THẬT/GIAN và TỪ CHỐI: tiền khớp tính tay. Hai người cùng vai trò và giao tiếp, cùng x: gian đơn phương > cùng thật > cùng gian > bị lừa.
6. Mỗi người tối đa 1 dự án mỗi lượt.
7. Nhiễu và tin đồn hoạt động khi ép 0 và 1.
8. Học: trong môi trường một hành động luôn có thưởng, tác tử phải học ra nó.
9. Cùng seed và config cho ra log giống hệt.

Trong trận, sau mỗi lượt kiểm bất biến (miền giá trị, ba chỉ số cao, tổng vai trò). Vi phạm thì dừng, ghi seed và số lượt.

## 9. Giao diện (Streamlit)
- **Trận đấu:** nhập seed và tham số, kết quả preflight, Bắt đầu / Tạm dừng / Đi 1 lượt, tua theo lượt, nhật ký sự kiện bằng câu tiếng Việt.
- **Cá nhân:** bảng lọc và sắp xếp (chỉ số, mục tiêu, tiền); bấm vào một người để xem lịch sử, bạn, thù.
- **Diễn biến:** tỷ lệ từng hành động, tỷ lệ làm thật, phá hoại, **tha thứ** (rủ hoặc làm thật với người đang nhớ CHƠI XẤU), bất bình đẳng tiền (hệ số Gini, tính trên tiền đã tịnh tiến để không âm), chỉ số trung bình, so sánh ba nhóm mục tiêu.
- **Quan hệ:** đồ thị mạng ai hợp tác với ai, ai phá ai.
- **So sánh:** chạy nhiều seed, quét một tham số, vẽ trung bình và khoảng dao động.

## 10. Cấu trúc gợi ý
`config.py`, `agent.py`, `rules.py`, `engine.py` (không phụ thuộc giao diện), `preflight.py`, `stats.py`, `app.py`, `tests/`, `README.md`. Dùng một `random.Random(seed)` duy nhất truyền vào mọi nơi.

## 11. Xong khi
- `pytest` và preflight đều đạt.
- 100 người x 500 lượt chạy không lỗi, đủ nhanh để xem thoải mái.
- Giao diện đã được mở và xem thật, không chỉ chạy lệnh.
- README nói rõ cách chạy, các mặc định ở mục 2 và giới hạn của kết luận.
