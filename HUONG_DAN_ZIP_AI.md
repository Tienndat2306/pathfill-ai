# PathFill AI: game đường đi phủ lưới (kiểu Zip) với 5+ thuật toán AI

> Hướng dẫn thực hiện đồ án từ A đến Z. Chạy hoàn toàn trên **máy local**, chưa deploy.
> Tên "PathFill" là tên đề xuất để tránh trùng nhãn hiệu "Zip" của LinkedIn. Hãy ghi rõ trong README là dự án lấy cảm hứng từ dạng puzzle này và **tự sinh toàn bộ màn chơi**, không sao chép dữ liệu của trang nào.

---

## 1. Mục tiêu và phạm vi

| Hạng mục | Nội dung |
|---|---|
| Bài toán | Đường đi Hamilton có ràng buộc trên lưới (có ô chặn, có tường, có checkpoint đánh số) |
| Chế độ chơi | Người chơi tự giải, có gợi ý (hint) |
| Chế độ AI Race | 5 thuật toán chạy song song trên cùng một màn, có thông số và điểm số, chọn ra người thắng |
| Màn chơi | **Sinh ngẫu nhiên** theo độ khó, có seed để tái lập |
| Ràng buộc cứng | AI **không bao giờ** được vi phạm (có lớp bảo vệ riêng, mục 6) |
| Môi trường | Local. Deploy là hướng phát triển sau (mục 13) |

### Luật chơi (hard constraints)

1. Đường đi là một chuỗi ô liên tiếp, mỗi bước sang ô **kề cạnh** (trên, dưới, trái, phải).
2. Không đi vào **ô chặn** (obstacle).
3. Không băng qua **tường** nằm giữa hai ô kề nhau.
4. Mỗi ô trống được đi qua **đúng một lần** (phủ kín toàn bộ ô trống).
5. Bắt đầu ở ô số `1`, kết thúc ở ô số lớn nhất `K`.
6. Các ô đánh số phải được đi qua **theo thứ tự tăng dần** 1, 2, ..., K.

---

## 2. Ngôn ngữ và công nghệ đề xuất

**Python 3.11+**. Lý do: hệ sinh thái AI/tối ưu mạnh (NumPy, OR-Tools, Matplotlib), viết thuật toán nhanh gọn, dễ đọc cho đồ án môn học.

| Thành phần | Thư viện |
|---|---|
| Giao diện + animation | `pygame-ce` (bản cộng đồng, cài và chạy ổn định hơn `pygame`) |
| Tính toán | `numpy` |
| Biểu đồ benchmark | `matplotlib`, `pandas` |
| Solver tham chiếu (tùy chọn) | `ortools` (CP-SAT) |
| Kiểm thử | `pytest` |
| Chất lượng code | `ruff`, `mypy` (tùy chọn) |

`requirements.txt`:

```
pygame-ce>=2.5
numpy>=1.26
matplotlib>=3.8
pandas>=2.1
pytest>=8.0
ortools>=9.9      # tùy chọn
```

Lưu ý hiệu năng: Python chậm hơn C++/Rust, nhưng với lưới ≤ 12×12 và có pruning thì vẫn đủ để so sánh thuật toán. Nếu cần tăng tốc phần lõi, dùng bitmask số nguyên thay cho `set`, hoặc sau này viết lại hàm nóng bằng `numba`.

---

## 3. Cấu trúc thư mục

```
pathfill-ai/
├── README.md
├── requirements.txt
├── pyproject.toml
├── src/pathfill/
│   ├── core/
│   │   ├── board.py          # Board, mã hóa ô, tường, checkpoint
│   │   ├── rules.py          # legal_moves, validate_path (nguồn sự thật DUY NHẤT về luật)
│   │   └── guard.py          # ConstraintGuard: chặn mọi nước đi sai của AI
│   ├── generator/
│   │   ├── hamilton.py       # sinh đường Hamilton ngẫu nhiên
│   │   ├── level_gen.py      # sinh màn theo độ khó
│   │   └── presets.py        # bảng cấu hình độ khó
│   ├── solvers/
│   │   ├── base.py           # giao thức Solver, StepEvent, Metrics
│   │   ├── pruning.py        # flood-fill, dead-end, parity... dùng chung
│   │   ├── dfs.py
│   │   ├── bfs.py
│   │   ├── astar.py
│   │   ├── sa.py             # Simulated Annealing
│   │   ├── aco.py            # Ant Colony Optimization (thuật toán con kiến)
│   │   ├── ga.py             # (bonus) Genetic Algorithm
│   │   └── cpsat.py          # (bonus) solver chính xác để đối chiếu
│   ├── analysis/
│   │   ├── scoring.py        # công thức chấm điểm
│   │   └── difficulty.py     # đo độ khó màn chơi
│   ├── ui/
│   │   ├── app.py            # vòng lặp chính, menu
│   │   ├── play_screen.py    # chế độ người chơi
│   │   ├── race_screen.py    # chế độ AI Race
│   │   └── widgets.py
│   └── cli.py                # python -m pathfill ...
├── benchmarks/
│   ├── run_benchmark.py
│   └── results/              # CSV + biểu đồ
├── tests/
└── docs/                     # ảnh, GIF demo, sơ đồ kiến trúc
```

Nguyên tắc: **`core/` không phụ thuộc UI**, solver chỉ biết `Board`. Nhờ vậy có thể chạy headless để benchmark, và sau này gắn vào web mà không sửa thuật toán.

---

## 4. Mô hình dữ liệu

### 4.1 Mã hóa

- Ô `(r, c)` có id `r * W + c`.
- Tập ô đã đi là **bitmask** số nguyên Python: `mask |= 1 << cell`.
- Trạng thái tìm kiếm: `(pos, mask)`. Số checkpoint kế tiếp suy ra được từ `mask`, nên không cần lưu thêm.
- Tường lưu dưới dạng tập cạnh không có hướng `frozenset({a, b})`, hoặc bảng kề `adj[cell] -> tuple[cell]` đã **loại sẵn** hàng xóm bị tường/ô chặn.

### 4.2 Board

```python
@dataclass(frozen=True)
class Board:
    h: int
    w: int
    blocked: frozenset[int]          # ô chặn
    walls: frozenset[frozenset[int]] # tường giữa 2 ô kề nhau
    checkpoints: dict[int, int]      # cell -> số thứ tự (1..K)
    seed: int | None = None

    @property
    def free_cells(self) -> int: ...
    @property
    def start(self) -> int: ...      # ô số 1
    @property
    def goal(self) -> int: ...       # ô số K
    @property
    def adj(self) -> list[tuple[int, ...]]: ...  # đã tính sẵn, cache
```

### 4.3 Giao thức solver (quan trọng cho chế độ Race)

Mỗi solver là một **generator** phát ra sự kiện từng bước. Nhờ đó UI có thể chạy 5 solver xen kẽ và vẽ animation mà không dùng đa luồng.

```python
@dataclass
class StepEvent:
    kind: Literal["place", "backtrack", "iteration", "solved", "failed"]
    path: list[int]            # đường đi hiện tại để vẽ
    nodes: int                 # số node/trạng thái đã duyệt
    info: dict                 # nhiệt độ (SA), pheromone (ACO), độ dài hàng đợi (BFS/A*)...

class Solver(Protocol):
    name: str
    def solve(self, board: Board, budget: Budget) -> Iterator[StepEvent]: ...
```

`Budget` gồm `max_seconds`, `max_nodes`, `max_memory_states` để thuật toán nào "nổ" cũng dừng được, ghi nhận là thất bại thay vì treo máy.

---

## 5. Sinh màn chơi động (random theo độ khó)

### 5.1 Bảng độ khó (gợi ý, có thể chỉnh)

| Chế độ | Lưới | Ô chặn | Tường | Checkpoint | Ghi chú |
|---|---|---|---|---|---|
| Easy | 5×5 | 0 | ít | 4–5 | Luôn nghiệm duy nhất |
| Medium | 7×7 | 2–3 | vừa | 6–8 | Luôn nghiệm duy nhất |
| Hard | 9×9 | 4–6 | nhiều | 8–10 | Cố gắng nghiệm duy nhất |
| Expert | 11×11 | 6–10 | nhiều | 10–12 | Chỉ đảm bảo có nghiệm |
| Insane | 12×12 | 8–14 | nhiều | 12–15 | Chỉ đảm bảo có nghiệm, dùng để "dìm" các thuật toán yếu |

Lưu trong `presets.py` dưới dạng dataclass để thêm chế độ mới chỉ cần thêm một dòng. Có thêm chế độ **Custom** cho người dùng tự chọn kích thước và số vật cản.

### 5.2 Quy trình sinh (generate from a solution)

Nguyên tắc: **sinh nghiệm trước, tạo đề sau**, nên màn nào cũng chắc chắn giải được.

1. **Chọn ô chặn** ngẫu nhiên, kiểm tra:
   - Các ô trống còn **liên thông**.
   - Điều kiện **chẵn lẻ (parity)**: tô bàn cờ, chênh lệch số ô đen và trắng còn lại không quá 1, nếu không thì không thể có đường Hamilton.
2. **Sinh một đường Hamilton ngẫu nhiên** phủ mọi ô trống:
   - Lưới không có ô chặn: bắt đầu từ đường zigzag (snake) rồi áp dụng nhiều phép xoay **backbite** ngẫu nhiên.
   - Lưới có ô chặn: dùng **phép xoay Pósa** (xem mục 7.4) hoặc DFS ngẫu nhiên có pruning, giới hạn số node. Thất bại thì chọn lại ô chặn.
3. **Chọn checkpoint** dọc theo đường nghiệm: ô đầu = 1, ô cuối = K, các số giữa đặt cách đều có nhiễu ngẫu nhiên.
4. **Thêm tường** vào các cạnh mà đường nghiệm **không** đi qua (tăng tính ràng buộc, giảm số nghiệm).
5. **Kiểm tra duy nhất nghiệm** (với Easy/Medium/Hard): chạy DFS có pruning, **đếm nghiệm và dừng khi đạt 2**. Nếu còn ≥ 2 nghiệm thì thêm checkpoint hoặc tường rồi lặp lại.
6. **Tối giản hóa** (tùy chọn): thử bỏ lần lượt từng checkpoint/tường, giữ lại thay đổi nếu nghiệm vẫn duy nhất. Kết quả là đề gọn, đẹp.
7. Lưu kèm metadata: `seed`, `uniqueSolution`, `difficulty_score`.

Mọi màn đều được sinh từ `random.Random(seed)`. Cho phép nhập seed để cả 5 thuật toán, hoặc bạn và giảng viên, cùng chơi lại đúng màn đó.

---

## 6. Ràng buộc cứng: đảm bảo AI không bao giờ vi phạm

Đây là yêu cầu bắt buộc, nên thiết kế **3 lớp bảo vệ**:

**Lớp 1: Sinh nước đi hợp lệ ngay từ đầu (by construction).**
Chỉ có **một** hàm quyết định luật: `rules.legal_moves(board, pos, mask)`. Hàm này đã loại: ô chặn, ô qua tường, ô đã đi, và ô đánh số sai thứ tự (chỉ được vào checkpoint số `next_cp`). Mọi solver **bắt buộc** gọi hàm này để sinh nước đi, không tự viết lại luật.

**Lớp 2: `ConstraintGuard` bọc ngoài mọi solver.**

```python
def guarded(solver, board, budget):
    for ev in solver.solve(board, budget):
        rules.assert_prefix_legal(board, ev.path, allow_incomplete=True)  # raise nếu sai
        yield ev
```

- Với DFS/BFS/A*/ACO: đường đi là tiền tố hợp lệ ở mọi thời điểm.
- Với SA/GA: đường đi phải **luôn là đường Hamilton hợp lệ về cạnh** (xem mục 7.4), chỉ được phép "xấu" ở ràng buộc mềm.
- Vi phạm cứng bị bắt: ghi `violations += 1`, đánh dấu thuật toán **bị loại** màn đó, điểm = 0. Mục tiêu của bạn là con số này luôn bằng 0, và có test chứng minh.

**Lớp 3: Kiểm tra độc lập kết quả cuối.**
`rules.validate_path(board, path)` kiểm tra đủ 6 luật ở mục 1, viết **tách biệt** với logic của solver (không dùng chung hàm sinh nước đi), để lỗi ở một nơi không che lấp lỗi ở nơi kia.

### Phân loại ràng buộc

| Loại | Ràng buộc | Cách xử lý |
|---|---|---|
| **Cứng** (không bao giờ được vi phạm) | Kề cạnh, không ô chặn, không qua tường, không đi lặp ô | Luôn thỏa trong mọi biểu diễn của AI |
| **Cứng ở đích** | Phủ kín mọi ô, đúng điểm đầu/cuối, đúng thứ tự số | Bắt buộc với đáp án cuối. Giữa chừng, SA/GA được xem là **ràng buộc mềm có phạt** |

---

## 7. Các thuật toán AI (5 bắt buộc + 2 bonus)

Mọi thuật toán dùng chung module `pruning.py`. Đây cũng là điểm để so sánh "thuật toán thuần" với "thuật toán có pruning".

### 7.0 Bộ cắt tỉa dùng chung (`pruning.py`)

| Kỹ thuật | Ý tưởng |
|---|---|
| Flood-fill | Mọi ô chưa đi phải còn nối được với đầu đường đi, nếu không thì cắt |
| Dead-end | Ô chưa đi chỉ còn ≤ 1 lối: chỉ hợp lệ nếu nó là ô đích. Có ≥ 2 ô như vậy (không phải đích) thì cắt |
| Parity | Số ô đen/trắng còn lại phải khớp với vị trí hiện tại và ô đích |
| Khoảng cách checkpoint | Manhattan từ `pos` tới checkpoint kế phải ≤ số ô còn có thể đi |
| Nước đi bắt buộc | Ô chỉ có đúng một lối vào/ra thì đi luôn |
| Warnsdorff | Khi sắp xếp nước đi, ưu tiên ô có **ít** lối ra nhất |

### 7.1 DFS (quay lui + pruning)

- Biểu diễn: `(pos, mask)`, đệ quy hoặc ngăn xếp tường minh (để dùng generator).
- Thứ tự thử nước đi: Warnsdorff.
- Mỗi nước đi gọi `feasible()` (flood-fill, dead-end, parity). Sai thì quay lui.
- Phát sự kiện `place` / `backtrack` để animation thấy "con rắn" tiến và lùi.
- Cũng là solver dùng để **đếm nghiệm** khi sinh màn (`limit=2`).

### 7.2 BFS

- Duyệt theo **lớp độ sâu**; state `(pos, mask)`, có tập `visited` để không duyệt lại.
- Vì mọi đường nghiệm có độ dài bằng nhau (`số ô trống - 1`), BFS không "tối ưu" hơn DFS, và **bộ nhớ sẽ bùng nổ**. Đây chính là điểm minh họa hay cho báo cáo.
- Bắt buộc có `max_memory_states`. Vượt ngưỡng thì dừng với kết quả `failed (memory limit)`.
- BFS vẫn dùng `legal_moves` và `feasible()` để cắt nhánh, nếu không sẽ không chạy nổi lưới 7×7.

### 7.3 A* (best-first có heuristic)

- Nút: `(pos, mask)`. Hàng đợi ưu tiên theo `f = g + h`.
- `g` = số bước đã đi. `h` ước lượng phần còn lại, ví dụ:
  `h = số ô chưa đi + w1 * số ô ngõ cụt + w2 * Manhattan(pos, checkpoint kế)`.
- **Lưu ý trung thực khi viết báo cáo**: do mọi nghiệm đều dài bằng nhau nên `g + (số ô chưa đi)` là hằng số, và heuristic ở trên **không đảm bảo admissible**. Thực chất đây là *best-first / weighted A\** chạy theo heuristic dẫn đường, không phải A\* tối ưu kinh điển. Hãy ghi rõ điều này, giảng viên sẽ đánh giá cao sự rõ ràng.
- Tie-break bằng Warnsdorff. Phát sự kiện kèm `open_size` và `closed_size`.

### 7.4 Simulated Annealing (SA) với ràng buộc cứng luôn thỏa

Đây là thuật toán cần thiết kế cẩn thận nhất để không vi phạm ràng buộc cứng.

- **Biểu diễn**: một **đường Hamilton hợp lệ** `p0, p1, ..., pn` trên đồ thị ô trống (đã có sẵn từ bước sinh ở mục 5.2, bỏ qua checkpoint).
- **Phép biến đổi (neighbor move) = phép xoay Pósa**: lấy đầu mút `pn`, chọn hàng xóm `pi` của nó trong đồ thị (`i < n-1`), đảo ngược đoạn `p(i+1)..pn`. Kết quả vẫn là đường Hamilton hợp lệ (mọi cạnh đều tồn tại trong đồ thị đã loại tường/ô chặn). Làm tương tự ở đầu mút `p0`.
  → Ràng buộc cứng **được bảo toàn bởi cấu trúc của phép biến đổi**.
- **Hàm năng lượng** (ràng buộc mềm cần tối thiểu hóa):

```
E = A * (đầu đường khác ô số 1) + A * (cuối đường khác ô số K)
  + B * (số cặp checkpoint sai thứ tự trên đường đi)
```

- `E = 0` thì đường đi thỏa mọi luật, bài đã giải xong.
- **Lịch làm nguội**: `T = T0 * alpha^k`, chấp nhận nước xấu hơn với xác suất `exp(-ΔE / T)`. Có tái khởi động (restart) khi kẹt.
- Phát sự kiện `iteration` kèm `E`, `T`, `best_E` để vẽ đường cong hội tụ.

### 7.5 ACO: thuật toán con kiến

- Mỗi **kiến** xây dựng một đường đi từ ô số 1: ở mỗi bước chỉ chọn trong `legal_moves` đã lọc (ràng buộc cứng luôn thỏa).
- Xác suất chọn cạnh `i → j`:

```
P(i→j) ∝ tau[i][j]^alpha * eta[j]^beta
```

  - `tau`: pheromone trên cạnh.
  - `eta`: heuristic, ví dụ `1 / (số lối ra của j)` kiểu Warnsdorff cộng điểm thưởng khi tiến gần checkpoint kế tiếp.
- Kiến bị kẹt (hết nước đi) thì kết thúc, ghi nhận **độ phủ** (số ô đã đi).
- **Cập nhật pheromone**: bay hơi `tau *= (1 - rho)`, rồi kiến tốt nhất (hoặc top-k) bồi thêm `Δtau ∝ độ phủ / tổng ô`.
- Một vòng lặp = một "thế hệ" đàn kiến (ví dụ 30 kiến). Dừng khi có kiến phủ kín và đúng đích.
- Phát sự kiện `iteration` kèm độ phủ tốt nhất và đường của kiến tốt nhất. Tùy chọn vẽ heatmap pheromone lên lưới.

### 7.6 (Bonus) Genetic Algorithm

- Cá thể là đường Hamilton hợp lệ (cùng biểu diễn với SA), đột biến = xoay Pósa, hàm thích nghi = `-E`.
- Lai ghép đơn giản: lấy tiền tố của cha, đoạn còn lại sửa theo thứ tự của mẹ rồi **sửa lỗi** về đường hợp lệ. Nếu quá phức tạp có thể chỉ dùng đột biến + chọn lọc (thực chất là evolution strategy).

### 7.7 (Bonus) CP-SAT của OR-Tools

- Mô hình hóa bằng `AddCircuit` (thêm một cạnh ảo từ ô cuối về ô đầu), kèm ràng buộc thứ tự checkpoint.
- Dùng làm **solver chuẩn đối chiếu**: nếu CP-SAT nói vô nghiệm mà màn sinh ra bảo có nghiệm thì generator có lỗi.
- Không đưa vào "cuộc đua animation" vì không phát ra từng bước, nhưng đưa vào bảng benchmark.

### Bảng tóm tắt so sánh kỳ vọng

| Thuật toán | Loại | Đảm bảo tìm ra nghiệm? | Điểm mạnh | Điểm yếu dự kiến |
|---|---|---|---|---|
| DFS + pruning | Hệ thống (exact) | Có (nếu đủ thời gian) | Nhanh, ít bộ nhớ | Có thể "nổ" ở lưới lớn nhiều ngõ cụt |
| BFS | Hệ thống (exact) | Có (nếu đủ bộ nhớ) | Minh họa rõ chi phí bộ nhớ | Bùng nổ bộ nhớ rất sớm |
| A* | Heuristic | Không đảm bảo tối ưu | Dẫn đường tốt, ít node hơn BFS | Phụ thuộc chất lượng heuristic |
| SA | Metaheuristic | Không | Không tốn bộ nhớ, ràng buộc cứng luôn thỏa | Có thể kẹt cực tiểu cục bộ |
| ACO | Metaheuristic | Không | Học dần cấu trúc màn | Chậm ở giai đoạn đầu, nhiều tham số |

---

## 8. Chế độ AI Race (so sánh 5 thuật toán)

### 8.1 Cách hoạt động

1. Người dùng chọn độ khó (hoặc nhập seed/kích thước), nhấn **Generate**. Hệ thống sinh **một** `Board`.
2. Màn hình chia thành **5 ô (panel)**, mỗi panel hiển thị cùng một bản sao của `Board`, tiêu đề là tên thuật toán.
3. Nhấn **Start**: vòng lặp chính gọi `next()` trên từng generator, **luân phiên**, mỗi khung hình mỗi solver tiến `k` sự kiện (thanh trượt tốc độ). Panel vẽ lại đường đi hiện tại.
4. Mỗi panel hiển thị số liệu thời gian thực (mục 8.2). Thuật toán nào **xong trước** (đúng nghiệm, qua kiểm tra độc lập) được đánh dấu cờ; panel của thuật toán thất bại báo lý do (hết giờ, hết bộ nhớ, kẹt).
5. Khi tất cả đã xong hoặc hết ngân sách: hiện **bảng xếp hạng** và điểm.
6. Tùy chọn **"Best of N"**: chạy N màn liên tiếp (cùng độ khó), cộng dồn điểm để chọn nhà vô địch, tránh may rủi của một màn.

### 8.2 Thông số hiển thị trên mỗi panel

| Thông số | Ý nghĩa |
|---|---|
| Trạng thái | Đang chạy / Đã giải / Thất bại (lý do) |
| Thời gian CPU | Chỉ tính thời gian **bên trong solver** (xem lưu ý dưới) |
| Số node mở rộng | Đếm trong solver |
| Bước quay lui / số lần restart | Tùy thuật toán |
| Bộ nhớ tương đối | Kích thước hàng đợi, tập visited, hoặc ma trận pheromone |
| Tiến độ | Số checkpoint đã đi đúng thứ tự / K và số ô đã phủ / tổng ô |
| Đặc thù | Nhiệt độ T và năng lượng E (SA), pheromone tốt nhất (ACO), open/closed (A*) |
| Vi phạm ràng buộc cứng | Luôn phải bằng **0** |

**Lưu ý đo thời gian công bằng**: vì animation xen kẽ các solver và vẽ hình tốn thời gian, **không** đo bằng đồng hồ tường. Hãy cộng dồn `time.perf_counter()` chỉ quanh lệnh `next(gen)` của từng solver. Với kết quả chính thức, chạy lại ở chế độ headless để số liệu sạch.

### 8.3 Công thức chấm điểm (`analysis/scoring.py`)

Tổng tối đa **100 điểm** cho mỗi màn, chuẩn hóa so với thuật toán tốt nhất cùng màn:

| Thành phần | Điểm tối đa | Công thức |
|---|---|---|
| Giải đúng | 50 | 50 nếu có nghiệm hợp lệ, ngược lại 0 |
| Tốc độ | 20 | `20 * t_min / t` (chỉ khi giải được) |
| Hiệu quả tìm kiếm | 15 | `15 * nodes_min / nodes` (chỉ khi giải được) |
| Bộ nhớ | 5 | `5 * mem_min / mem` (chỉ khi giải được) |
| Độ tin cậy | 10 | 10 nếu 0 vi phạm cứng, nếu có vi phạm thì **toàn bộ điểm = 0** |

Nếu **không giải được**, thuật toán vẫn nhận điểm tiến độ:
`điểm = 30 * (độ phủ tốt nhất / tổng ô) * (số checkpoint đúng thứ tự / K)`, trần 30 điểm, và không có điểm tốc độ/hiệu quả/bộ nhớ.

Người thắng = tổng điểm cao nhất. Hòa thì xét thời gian nhỏ hơn. Công thức nên đặt ở một file và ghi rõ trong README để tiện điều chỉnh khi bảo vệ.

---

## 9. Chế độ người chơi

- Kéo chuột (hoặc phím mũi tên) để vẽ đường đi từ ô số 1. Hỗ trợ **Undo**, **Clear**, bộ đếm thời gian.
- Phát hiện thắng bằng `rules.validate_path`.
- **Hint**:
  - Hint cứng: chạy DFS từ trạng thái hiện tại, gợi ý nước kế của nghiệm.
  - Hint kiểu dạy học: nêu lý do ngắn ("ô này chỉ còn một lối vào nên đường phải đi qua").
- Nút "AI giải giúp" gọi một solver bất kỳ, chạy animation trên chính bàn chơi.

---

## 10. Đo độ khó màn chơi (`analysis/difficulty.py`)

- Số node DFS mở rộng, độ sâu nhánh sai lớn nhất ("trap depth").
- Tỉ lệ **nước đi bắt buộc / nước đi phải đoán** khi chạy một solver mô phỏng người chỉ dùng luật suy luận đơn giản.
- Gán nhãn Easy/Medium/Hard dựa trên các ngưỡng đó, dùng để kiểm tra generator có sinh đúng độ khó mong muốn.

---

## 11. Kiểm thử (pytest)

| Nhóm test | Nội dung |
|---|---|
| `rules` | Các trường hợp đúng/sai cho từng luật: ô chặn, tường, lặp ô, sai thứ tự số, thiếu ô |
| `guard` | Cố tình đưa solver "hỏng" đi sai luật, guard phải bắt được |
| `generator` | 500 màn ngẫu nhiên mỗi độ khó: luôn có nghiệm; Easy/Medium luôn duy nhất nghiệm; cùng seed ra cùng màn |
| `solvers` | Màn nhỏ đã biết đáp án: DFS/BFS/A* ra đúng nghiệm; SA/ACO ra đường hợp lệ khi thành công |
| **invariant** | Chạy mọi solver trên 200 màn, khẳng định `violations == 0` ở **mọi** `StepEvent` |
| `scoring` | Điểm nằm trong [0, 100], thuật toán có vi phạm thì điểm bằng 0 |
| Đối chiếu | CP-SAT và DFS cùng kết luận có/vô nghiệm trên các màn nhỏ |

---

## 12. Benchmark và báo cáo

`benchmarks/run_benchmark.py` chạy headless:

- Lưới 5×5 → 12×12, mỗi cỡ **≥ 50 màn** (cố định danh sách seed để tái lập), mỗi thuật toán chạy tối đa `T` giây (ví dụ 10 s). SA/ACO là ngẫu nhiên nên chạy **nhiều lần** mỗi màn và lấy trung bình.
- Xuất CSV: `algo, size, seed, solved, time, nodes, memory, violations, score`.
- Biểu đồ cần có:
  1. Tỉ lệ giải được theo kích thước lưới (mỗi thuật toán một đường).
  2. Thời gian trung vị theo kích thước (thang log).
  3. Số node/bộ nhớ theo kích thước.
  4. Đường hội tụ của SA (E theo vòng lặp) và ACO (độ phủ theo thế hệ).
  5. Biểu đồ cột tổng điểm của chế độ Race trên N màn.
- Phần nhận xét trong báo cáo: giải thích **vì sao** BFS bùng nổ bộ nhớ, vì sao A*/DFS có pruning mạnh, khi nào metaheuristic thua/thắng, ảnh hưởng của tham số (nhiệt độ, `alpha/beta/rho`).

---

## 13. Lộ trình thực hiện (khoảng 3–4 tuần)

| Giai đoạn | Việc cần làm | Sản phẩm kiểm tra |
|---|---|---|
| **Tuần 1 (ngày 1–3)** | Khởi tạo repo, `Board`, `rules`, `guard`, test luật | `pytest` pass nhóm rules/guard |
| | (ngày 4–7) `pruning`, DFS, đếm nghiệm, UI chế độ chơi cơ bản | Người chơi vẽ và thắng được màn nhỏ |
| **Tuần 2 (ngày 8–10)** | Generator: Hamilton ngẫu nhiên, đặt checkpoint/tường, duy nhất nghiệm | 500 màn sinh ra đều hợp lệ |
| | (ngày 11–14) Độ khó + bảng presets, ô chặn, seed | Chế độ Easy → Insane chạy được |
| **Tuần 3 (ngày 15–17)** | BFS, A* | So sánh node với DFS |
| | (ngày 18–21) SA (xoay Pósa), ACO | Test invariant `violations == 0` |
| **Tuần 4 (ngày 22–24)** | Chế độ AI Race: 5 panel, thông số, chấm điểm, bảng xếp hạng | Race chạy mượt trên Expert |
| | (ngày 25–28) Benchmark, biểu đồ, README, GIF demo, bonus (GA/CP-SAT) | Báo cáo + repo hoàn chỉnh |

Nếu thiếu thời gian, ưu tiên cắt: GA, CP-SAT, heatmap pheromone, tối giản hóa đề. **Không cắt**: guard, test invariant, benchmark.

### Một số cạm bẫy thường gặp

- Quên kiểm tra **parity** nên sinh ra màn vô nghiệm khi có ô chặn.
- Dùng `set` Python cho `visited` làm chậm. Hãy dùng bitmask.
- BFS ăn hết RAM làm treo máy: luôn có `max_memory_states`.
- SA không giữ được tính hợp lệ nếu dùng phép đổi chỗ hai ô ngẫu nhiên (sẽ phá cạnh kề). Chỉ dùng phép xoay Pósa.
- Đo thời gian gồm cả thời gian vẽ nên số liệu sai.
- Quên cố định seed khi benchmark làm kết quả không tái lập được.

---

## 14. Chạy dự án (local)

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python -m pathfill play --level easy
python -m pathfill race --level hard --seed 42
python -m pathfill race --level expert --rounds 5      # best of 5
python -m pathfill bench --sizes 5 7 9 11 --per-size 50
pytest -q
```

---

## 15. Hướng phát triển (sau này, chưa làm)

- Deploy: tách `core/`, `generator/`, `solvers/` thành backend **FastAPI**, frontend React/Canvas, truyền `StepEvent` qua WebSocket để animation trên web.
- Thêm thuật toán: Tabu Search, Beam Search, hybrid ACO + DFS, solver SAT.
- Học máy: huấn luyện mạng học heuristic cho A*/DFS, hoặc RL chọn nước đi (hợp với hướng Data Science).
- Chế độ thử thách theo ngày (daily seed), bảng xếp hạng, lưu lịch sử.

---

## 16. Checklist README khi đưa lên GitHub

- [ ] Tên dự án riêng + dòng "lấy cảm hứng từ dạng puzzle path-fill, không liên kết với LinkedIn".
- [ ] GIF demo chế độ Race (5 panel) và chế độ chơi.
- [ ] Sơ đồ kiến trúc (core → solvers → UI) và phần mô tả 3 lớp bảo vệ ràng buộc.
- [ ] Bảng mô tả từng thuật toán + tham số mặc định.
- [ ] Công thức chấm điểm.
- [ ] Bảng/biểu đồ benchmark kèm nhận xét.
- [ ] Hướng dẫn cài đặt và các lệnh chạy ở mục 14.
- [ ] Badge test (GitHub Actions chạy `pytest`), license (MIT).
