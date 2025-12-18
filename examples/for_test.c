// examples/for_test.c
// 覆盖点：
// 1) for 初始化为声明（int i=0）
// 2) for 初始化为表达式（k=0）
// 3) 空 init/step 的 for
// 4) 后缀自增 k++
// 5) 关系、逻辑、取反、一元运算
// 6) continue/break（此文件仅使用 continue，若需 break 可自行添加）

int sum = 0, j = 0;       // 顶层声明（带初始化列表）

// for-1: 声明初始化 + 关系 + 加法
for (int i = 0; i < 5; i = i + 1) {
    sum = sum + i;
}

int k;                    // 顶层声明
k = 0;                    // 赋值语句

// for-2: 表达式初始化 + 后缀自增
for (k = 0; k < 2; k++) {
    sum = sum + k;
}

// for-3: 空 init/step，条件使用逻辑或与关系
for (; sum < 12 || j < 1; ) {
    sum = sum + 1;
}

// for-4: 使用 continue（无条件，仅作为控制流测试）
for (j = 3; j > 0; j = j - 1) {
    continue;
}

// for-5: 取反与等于，逐步将 sum 减至 0
for (; !(sum == 0); sum = sum - 1) {
    ; // 空语句
}

