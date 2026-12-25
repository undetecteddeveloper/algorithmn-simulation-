# Công ty giả lập

Mô phỏng theo tác tử một công ty cỡ trung: mỗi người có **năng lực**, **giao tiếp**, **vai trò**
(không ai cao cả ba) và một mục tiêu riêng (Tiền, Thăng chức hoặc Chỉ số). Mỗi tuần họ tự rèn,
giúp, rủ làm chung hoặc phá người khác. Không ai được gán tính cách: tất cả học từ số 0.

Câu hỏi: *trong luật đối xứng, không cài sẵn kết quả, họ sẽ làm gì, hợp tác với ai, giải quyết
vấn đề ra sao?* Đề bài đầy đủ ở [HANDOFF.md](HANDOFF.md).

## Cách chạy

Cần Python 3.10 trở lên.

```bash
pip install -r requirements.txt
```

**Xuất báo cáo HTML** (một file, mở bằng trình duyệt, không cần mạng; dùng khi chạy trên cloud):

```bash
python report.py --seed 42 --sweep
```

File nằm ở `reports/bao_cao_seed42.html`. Trong đó có biểu đồ, thanh tua từng tuần, bảng cá nhân,
đồ thị quan hệ, nhật ký bằng tiếng Việt và mục kiểm độ vững.

| Tuỳ chọn | Ý nghĩa |
|---|---|
| `--seed 7` | trận khác |
| `--sweep` | thêm mục "Độ vững" (khoảng 1 phút trên máy 4 nhân) |
| `--sweep-seeds 20` | nhiều seed hơn cho mục đó |
| `--people 60 --turns 300` | đổi quy mô |
| `--set noise=0.1` | đổi một tham số bất kỳ trong `config.py` (lặp lại được) |
| `-o ten_file.html` | đổi nơi lưu |
| `--compare help_cost=0` | thêm trận đối chứng cùng seed và tab "So sánh"; lặp lại được, tối đa 3 |

So hai luật "Giúp tốn phí" và "Giúp miễn phí" trong một file:

```bash
python report.py --seed 42 --set help_cost=1 --compare help_cost=0 --sweep -o reports/so_sanh_phi_giup_seed42.html
```

**Giao diện tương tác** (chạy trên máy của bạn):

```bash
streamlit run app.py
```

Kiểm tra riêng:

```bash
python preflight.py
```

```bash
pytest
```

```bash
python sweep.py --seeds 8
```

`preflight` (9 mục ở mục 8 của đề bài) luôn chạy trước mỗi trận. Trượt mục nào thì giao diện khoá
nút Bắt đầu và lệnh xuất báo cáo dừng lại. Trong trận, sau mỗi lượt có kiểm bất biến; vi phạm thì
dừng và ghi seed, số lượt.

So bốn tổ hợp (Giúp miễn phí hay tốn phí, có hay không có Nghỉ), mất khoảng 4 phút trên máy 4 nhân:

```bash
python report.py --seed 42 --set allow_rest=true --compare allow_rest=false --compare help_cost=1 --compare help_cost=1,allow_rest=false --sweep -o reports/so_sanh_nghi_seed42.html
```

## Cấu trúc

| File | Nội dung |
|---|---|
| `config.py` | mọi tham số |
| `agent.py` | trạng thái cá nhân, ε-greedy, cách học |
| `rules.py` | luật |
| `engine.py` | vòng lặp trận (không phụ thuộc giao diện) |
| `preflight.py` | kiểm tra trước trận |
| `stats.py`, `sweep.py` | thống kê, chạy nhiều seed, độ vững |
| `text.py` | đổi sự kiện thành câu tiếng Việt |
| `report.py`, `report_template.html` | báo cáo HTML tĩnh |
| `app.py` | Streamlit |

## Mặc định do trợ lý đề xuất (bạn CHƯA duyệt)

Bạn mới chốt: bối cảnh công ty, ba thuộc tính, tối đa hai cái cao, chỉ số đầu ngẫu nhiên, đổi thế
mạnh có đánh đổi, mỗi người một mục tiêu, có phá hoại và lừa lọc, luật đơn giản, Python có thống kê.
**Mọi thứ còn lại là đề xuất**, đều sửa được trong `config.py`:

- 100 người, 500 lượt, 1 lượt = 1 tuần; chỉ số 0..10, "cao" là từ 7; tiền đầu 10, được âm.
- Tự học từ số 0 (bạn mới chỉ trả lời về chỉ số ban đầu).
- Tổng điểm vai trò cả công ty không đổi (`role_zero_sum`).
- Không có hành động "nghỉ" (`allow_rest = false`).
- Lương `0.2 × vai trò`; tự rèn phí 1, thành công 30%; giúp miễn phí (`help_cost = 0`), thành công
  `30% + 5% × giao tiếp`.
- Phá: phí 1, thành công 50%, bị phát hiện `10% + 6% × giao tiếp nạn nhân`.
- Dự án: công bỏ ra = năng lực + 1; quỹ = `(1.2 + 0.06 × giao tiếp trung bình) × tổng công`;
  chia theo `vai trò + 1`; lỡ tay 3%.
- Tin đồn: xác suất `giao tiếp / 10`, đến 3 người chưa biết thủ phạm.
- Thưởng theo mục tiêu như mục 5 của đề bài; γ 0.9, nhìn 10 lượt, tốc độ học 0.1, ε từ 0.2 về 0.02.

### Chỗ đề bài chưa nói rõ và cách tôi hiểu

- "Hành động tốn phí" gồm tự rèn, phá, và giúp nếu `help_cost > 0`. Công trong dự án không bị chặn,
  nên tiền có thể âm.
- Người được giúp nhớ "tử tế" kể cả khi việc giúp không thành.
- Phá không thành vẫn có thể bị phát hiện.
- Kẻ phá đã kịch trần vai trò thì điểm cướp được sang người khác.
- Không ai còn vai trò để nhường thì không thăng được; không ai nhận nổi điểm vai trò bị đánh đổi
  thì hạ thuộc tính còn lại (chỉ xảy ra ở công ty rất nhỏ).
- Đã đi rủ thì không nhận lời khác, kể cả khi lời mời của mình bị từ chối.
- Mọi lựa chọn dựa trên trạng thái đầu lượt; hiệu ứng áp dụng lên trạng thái hiện tại.
- Lựa chọn thật/gian của người rủ chỉ được học khi dự án thật sự diễn ra.
- ε giảm tuyến tính theo số lượt.
- "Tỷ lệ tha thứ" = (số lần rủ, hoặc nhận lời và định làm thật, với người đang nhớ là chơi xấu) /
  (tổng số lần rủ, hoặc nhận lời và định làm thật).

Không tham số nào được chỉnh để ra kết quả đẹp.

## Kết quả với mặc định, Giúp miễn phí (8 seed, 42–49, nửa sau trận)

| Nhận định | Đánh giá |
|---|---|
| Sau khi học, người ta ít đi phá hơn chọn bừa (17% so với 29%) | **Đứng vững** ở cả 8 biến thể, 64/64 trận |
| Người ta làm thật nhiều hơn gian | **Không đúng** (trung bình 45%, chọn bừa 50%) |
| Có qua có lại: làm thật với người tử tế nhiều hơn với người chơi xấu | Hầu như không thấy (30% so với 30%) |
| Tẩy chay người chơi xấu (từ chối nhiều hơn) | Hầu như không thấy (37% so với 37%) |
| Tha thứ vẫn xảy ra | Đúng, nhưng chọn bừa cũng vậy, nên **không** phải điều học được |
| Nhóm nào đạt mục tiêu của mình tốt nhất; bất bình đẳng tăng hay giảm | Tuỳ seed và giả định |

Một trận đơn lẻ có thể lệch xa trung bình: riêng seed 42 có tỷ lệ làm thật 51%, mức cao nhất trong
khoảng 37–51% của 8 seed.

## Thử nghiệm: Giúp tốn phí 1 (8 seed, 42–49)

Chỉ đổi `help_cost` từ 0 thành 1. Mặc định của chương trình **vẫn là 0** cho đến khi bạn quyết.

| Số đo (nửa sau trận) | Miễn phí | Phí 1 |
|---|---|---|
| Lượt đi giúp | 32% | 12% |
| Lượt đi phá (chọn bừa: khoảng 28%) | 17% | 31% |
| Tỷ lệ làm thật | 45% | 41% |
| Năng lực trung bình cuối trận | 9.8 | 1.1 |
| Giao tiếp trung bình cuối trận | 9.8 | 1.5 |
| Gini cuối trận | 0.24 | 0.31 |

Phí làm mất chuyện "cả công ty 10/10" nhưng đẩy sang cực ngược lại: giúp hiếm đi, phá nhiều hơn cả
mức chọn bừa, năng lực và giao tiếp cả công ty sụp. Mốc chọn bừa giữ được khoảng 7.8 ở cả hai luật,
nên sự sụp đổ đến từ việc học, không phải từ bản thân khoản phí. Ba nhóm mục tiêu bắt đầu khác nhau:
nhóm Chỉ số có tổng chỉ số cao nhất (63/64 trận), nhóm Tiền lại gần như không bao giờ giàu nhất
(3/64). Thử phí 0.5 và 2 cho cùng hướng.

## Thử nghiệm: thêm hành động Nghỉ (8 seed, 42–49)

Nghỉ không tốn gì và không tác động ai. Mặc định của chương trình **vẫn là không có**.

| Số đo (nửa sau trận) | Giúp miễn phí | + Nghỉ | Giúp phí 1 | + Nghỉ |
|---|---|---|---|---|
| Lượt nghỉ | – | 10% | – | 6% |
| Lượt đi giúp | 32% | 28% | 12% | 11% |
| Lượt đi phá | 17% | 14% | 31% | 29% |
| Tỷ lệ làm thật | 45% | 45% | 41% | 41% |
| Năng lực trung bình cuối trận | 9.8 | 9.8 | 1.1 | 1.6 |
| Giao tiếp trung bình cuối trận | 9.8 | 9.8 | 1.5 | 2.0 |

Nghỉ được dùng ít và hầu như không đổi bức tranh: phá giảm vài điểm phần trăm, còn cảnh 10/10 (khi
giúp miễn phí), sự sụp đổ chỉ số (khi giúp tốn phí) và việc thiếu "có qua có lại" đều còn nguyên.
Phí giúp mới là thứ quyết định chỉ số đi lên hay đi xuống.

## Giới hạn của kết luận

- Đây là mô phỏng theo luật tự đặt, không phải bằng chứng về con người thật.
- Với mặc định, **Giúp** vừa miễn phí vừa không rủi ro, nên nó kiêm luôn vai trò "không làm gì". Vì giúp dễ
  thành công, năng lực và giao tiếp của gần như cả công ty tiến đến 10/10; ràng buộc "không cao cả
  ba" khi đó ép vai trò xuống quanh 5–6. Cho giúp tốn phí hay thêm hành động "nghỉ" đều không giải
  quyết được (xem hai thử nghiệm ở trên).
- Trong một dự án đơn lẻ, gian lời hơn làm thật trừ khi phần chia theo vai trò của mình rất lớn.
  Muốn có qua có lại thì phải gặp lại nhau, mà 100 người ghép cặp rộng và cách học chỉ nhìn 10 tuần
  nên lợi ích đó yếu.
- Mỗi người chỉ nhớ sự việc gần nhất và học bằng bảng giá trị đơn giản. Không thấy một hành vi
  không có nghĩa là nó không thể xuất hiện với cách học khác.
- ε giảm dần, nên một phần thay đổi theo thời gian chỉ là do bớt thử ngẫu nhiên.
- `γ`, `k`, độ nhiễu và `role_zero_sum` có thể làm đổi kết luận; đã quét ở mục Độ vững, nhưng chỉ
  đổi từng thứ một và 8 seed là ít.
- Gini tính trên tiền đã tịnh tiến để không âm, nên phụ thuộc vào người nghèo nhất.
