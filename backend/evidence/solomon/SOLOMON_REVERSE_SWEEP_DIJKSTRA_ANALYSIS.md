# Thực nghiệm Solomon Reverse-Pickup: Sweep + Dijkstra

## 1. Mục đích và phạm vi

Tài liệu này ghi nhận kết quả của **Sweep + Dijkstra** trên sáu instance Solomon Reverse-Pickup: C101-RP, C201-RP, R101-RP, R201-RP, RC101-RP và RC201-RP. Mỗi instance chạy với bốn seed `100`--`103`, tổng cộng 24 lần chạy.

Phương pháp dùng đúng luồng chung với Tabu, ALNS và GVNS:

```text
Input Solomon Reverse-Pickup
    -> Sweep tạo các cụm/tuyến khả thi ban đầu
    -> Dijkstra chỉ thử sắp lại thứ tự trạm bên trong từng tuyến Sweep
    -> Giữ thứ tự Dijkstra chỉ khi route mới feasible và ngắn hơn route Sweep
    -> Evaluator chấm kết quả
```

Vì vậy, **Sweep quyết định station nào thuộc xe/tuyến nào**; Dijkstra không được phép chuyển station giữa route, tạo xe mới, giảm số xe, 2-opt, swap, relocate hoặc dùng local search. Đây là baseline “sắp thứ tự trong cụm Sweep bằng cost shortest path”, không phải Dijkstra giải VRPTW toàn cục.

Evidence mỗi lần chạy nằm tại:

```text
backend/evidence/solomon/<INSTANCE>/sweep_dijkstra_seed_<SEED>.json
```

## 2. Dijkstra hoạt động như thế nào trong benchmark

### 2.1. Graph và shortest-path cost

Mỗi instance có 101 node gồm 1 depot và 100 station. Benchmark tạo complete weighted graph; trọng số cạnh giữa node `i` và `j` là Euclidean distance:

```text
w(i, j) = sqrt((x_i - x_j)^2 + (y_i - y_j)^2)
```

Dijkstra được cài bằng hàng đợi ưu tiên `heapq`, chạy từ node hiện tại đến các node còn lại và cache cost theo source node. Trong graph Euclidean đầy đủ, cạnh trực tiếp đã là shortest path:

```text
d_G(i, j) = w(i, j)
```

vì mọi đường vòng đều có độ dài không nhỏ hơn cạnh trực tiếp theo bất đẳng thức tam giác. Vì vậy, Dijkstra ở đây không tìm “đường đô thị” mới; nó cung cấp cost chuẩn để chọn station trong từng cụm Sweep.

### 2.2. Sắp thứ tự trong từng tuyến Sweep

Với một route Sweep đã có tập station cố định `R`, Dijkstra bắt đầu ở depot và lặp:

```text
j* = argmin { d_G(i, j) | j chưa chọn trong R và append(partial_route, j) feasible }
```

Trong đó:

- `i` là node hiện tại;
- `j` là station chưa được sắp trong chính route Sweep đó;
- `d_G(i,j)` là shortest-path cost do Dijkstra trả về;
- `append(..., j) feasible` kiểm tra capacity, time window và thời điểm quay về depot;
- nếu hòa cost, ưu tiên `time_window_end` nhỏ hơn, rồi `station id` nhỏ hơn.

Nếu greedy không thể sắp hết station của route mà vẫn feasible, hoặc route mới không ngắn hơn route Sweep, hệ thống **giữ nguyên route Sweep**. Quy tắc này bảo đảm Dijkstra không làm giảm feasibility hay làm kết quả xấu hơn baseline Sweep.

## 3. Cấu hình và cách tính chỉ số

| Nội dung | Giá trị |
|---|---|
| Instance | C101, C201, R101, R201, RC101, RC201 Reverse-Pickup |
| Số station mỗi instance | 100 |
| Seed | 100--103 |
| Nghiệm đầu | Sweep khả thi hiện có |
| Graph | Complete Euclidean graph |
| Travel time | Bằng Euclidean distance |
| Constraint | Capacity, station time window, depot horizon, fleet limit |
| Bước hậu xử lý | Không có local search hay đổi station giữa route |
| Điều kiện nhận route mới | Feasible và distance nhỏ hơn route Sweep tương ứng |

Với `D_r` là total distance của seed `r`, số liệu báo cáo là:

```text
Distance TB = (D_100 + D_101 + D_102 + D_103) / 4

SD mẫu = sqrt(sum((D_r - Distance TB)^2) / (4 - 1))

Improvement(%) = (D_sweep - Distance TB) / D_sweep x 100
```

Dijkstra không có bước ngẫu nhiên, nên seed chỉ được lưu để đồng nhất protocol. `Iteration TB = 1 (sắp thứ tự)` nghĩa là một lượt xử lý tất cả route Sweep, không tương đương iteration của Tabu, ALNS hoặc GVNS.

## 4. Kết quả tổng hợp theo instance

Các cột được giữ tương tự bảng tổng hợp của Tabu, ALNS và GVNS. Thêm `Feasible rate` để kiểm chứng ràng buộc; trong lần chạy này tất cả nghiệm đều feasible.

| Instance | Thuật toán | Feasible rate | Xe TB | Khoảng cách cuối TB ± SD | Cải thiện so với Sweep TB | Runtime TB (s) | Iteration TB |
|---|---|---:|---:|---:|---:|---:|---:|
| C101-RP | Sweep + Dijkstra | 4/4 | 10.00 | 894.86 ± 0.00 | 0.00% | 0.061 | 1 (sắp thứ tự) |
| C201-RP | Sweep + Dijkstra | 4/4 | 4.00 | 1,103.28 ± 0.00 | 0.00% | 0.119 | 1 (sắp thứ tự) |
| R101-RP | Sweep + Dijkstra | 4/4 | 22.00 | 2,048.81 ± 0.00 | 0.00% | 0.054 | 1 (sắp thứ tự) |
| R201-RP | Sweep + Dijkstra | 4/4 | 5.00 | 1,475.02 ± 0.00 | 0.00% | 0.097 | 1 (sắp thứ tự) |
| RC101-RP | Sweep + Dijkstra | 4/4 | 18.00 | 2,224.02 ± 0.00 | 0.00% | 0.060 | 1 (sắp thứ tự) |
| RC201-RP | Sweep + Dijkstra | 4/4 | 5.00 | 2,100.12 ± 0.00 | 0.00% | 0.096 | 1 (sắp thứ tự) |

### 4.1. Kiểm tra feasibility và kết quả reorder

| Instance | Capacity violation | Time-window violation | Depot violation | Fleet violation | Route Dijkstra được nhận | Route giữ nguyên Sweep |
|---|---:|---:|---:|---:|---:|---:|
| C101-RP | 0 | 0 | 0 | 0 | 0/10 | 10/10 |
| C201-RP | 0 | 0 | 0 | 0 | 0/4 | 4/4 |
| R101-RP | 0 | 0 | 0 | 0 | 0/22 | 22/22 |
| R201-RP | 0 | 0 | 0 | 0 | 0/5 | 5/5 |
| RC101-RP | 0 | 0 | 0 | 0 | 0/18 | 18/18 |
| RC201-RP | 0 | 0 | 0 | 0 | 0/5 | 5/5 |

## 5. Vì sao kết quả bằng Sweep ở cả sáu instance?

Kết quả `0.00%` không phải lỗi chạy thuật toán. Nó phản ánh trực tiếp hai đặc điểm của bài toán và thiết kế so sánh:

1. **Sweep hiện có đã tạo route theo feasible insertion có xét distance.** Khi thêm từng station theo góc, Sweep thử các vị trí chèn trong route hiện có, chỉ nhận vị trí feasible và chọn phương án có route distance nhỏ nhất. Do đó thứ tự trong mỗi cụm đã được tinh chỉnh cục bộ, không phải một thứ tự góc đơn giản.
2. **Dijkstra không tạo cost mới trên complete Euclidean graph.** Vì `d_G(i,j)` bằng cạnh Euclidean trực tiếp, Dijkstra chỉ đưa ra quyết định “chọn station gần nhất kế tiếp” trong cùng cụm, chứ không thay đổi distance matrix.
3. **Time window hạn chế thứ tự thay thế.** Một thứ tự có vẻ gần hơn theo hình học có thể khiến station sau trễ window hoặc về depot quá hạn. Các route như vậy bị loại.
4. **Chính sách an toàn giữ Sweep khi không tốt hơn.** Route Dijkstra chỉ được nhận khi vừa feasible vừa có distance nhỏ hơn nghiêm ngặt. Trong 64 route Sweep của sáu instance, không route nào thỏa hai điều kiện này; vì thế output giữ nguyên hoàn toàn Sweep.

Nói ngắn gọn, Dijkstra không làm nghiệm xấu đi, nhưng cũng không đủ khả năng thay đổi phân cụm hoặc sửa quyết định liên route để vượt Sweep. Đây là kết quả hợp lý của baseline được giới hạn chỉ ở sắp thứ tự trong cụm.

## 6. Đánh giá công bằng với Tabu, ALNS và GVNS

| Khía cạnh | Sweep + Dijkstra | Sweep + Tabu / ALNS / GVNS |
|---|---|---|
| Nghiệm đầu | Cùng Sweep | Cùng Sweep |
| Có đổi station giữa route? | Không | Có, tùy operator |
| Có thay số xe? | Không | Có thể có |
| Cơ chế cải thiện | Nearest-feasible order trong route cố định | Local search hoặc tái cấu trúc nghiệm |
| Runtime | Khoảng 0.05--0.11 giây | Budget danh nghĩa 5 giây |
| Kết quả trên 6 instance | Giữ đúng Sweep, feasible 24/24 | Có thể cải thiện Sweep |

Sweep + Dijkstra là baseline hợp lệ vì dùng cùng input, cùng nghiệm Sweep và cùng evaluator. Tuy nhiên nó **không ngang hàng về phạm vi tìm kiếm** với ba metaheuristic: Tabu có 2-opt/swap/relocate; ALNS có destroy--repair; GVNS có Shaking và VND. Vì vậy, kết quả 0% cần được diễn giải là giới hạn của Dijkstra route ordering trong dữ liệu Euclidean/time-window này, không phải kết luận Dijkstra là thuật toán yếu trong mọi bài toán shortest path.

## 7. Lệnh tái lập

Chạy một instance:

```powershell
cd D:\NCKH2026\vrptw-ctu-bus-routing-flutter\backend
python -m app.services.student_routing.solomon.dijkstra_benchmark_runner --instance C101 --seed 100
```

Chạy 6 instance x 4 seed:

```powershell
$instances = "C101", "C201", "R101", "R201", "RC101", "RC201"
$seeds = 100..103

foreach ($instance in $instances) {
  foreach ($seed in $seeds) {
    python -m app.services.student_routing.solomon.dijkstra_benchmark_runner --instance $instance --seed $seed
  }
}
```

## 8. Kết luận có thể dùng trong báo cáo

> Sweep + Dijkstra được xây dựng bằng cách giữ nguyên phân cụm/tuyến ban đầu của Sweep và dùng chi phí shortest path Dijkstra để thử sắp lại thứ tự ghé trạm trong từng tuyến. Trên sáu instance Solomon Reverse-Pickup, phương pháp tạo nghiệm khả thi ở toàn bộ 24 lần chạy, sử dụng cùng số xe và giữ nguyên khoảng cách của Sweep. Kết quả không cải thiện do nghiệm Sweep đã dùng feasible insertion có xét distance, trong khi graph Solomon là complete Euclidean graph nên Dijkstra không tạo chi phí giữa các node tốt hơn cạnh trực tiếp; các thứ tự thay thế còn bị giới hạn bởi time window. Điều này cho thấy Dijkstra phù hợp làm baseline sắp thứ tự nhanh, nhưng không đủ để thay thế các metaheuristic có khả năng tái cấu trúc station giữa route như Tabu, ALNS và GVNS.
