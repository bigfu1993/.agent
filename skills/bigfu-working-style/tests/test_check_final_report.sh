#!/bin/sh
set -eu

skill_dir=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
script="$skill_dir/scripts/check-final-report.sh"
project_root=${1:-$skill_dir}

fail() {
    echo "ERR $*" >&2
    exit 1
}

run_good_stdin() {
    output=$(printf '%s\n' \
        '**1. 执行结果**' \
        '1. ok' \
        '**2. 阶段进度**' \
        '- 进度百分比：1%' \
        '**3. 下一步建议**' \
        '1. ok' | sh "$script" "$project_root" -)
    printf '%s\n' "$output" | grep -F 'response-check=ok' >/dev/null || fail 'valid stdin draft should pass'
}

run_empty_stdin_fails() {
    if output=$(printf '' | sh "$script" "$project_root" - 2>&1); then
        printf '%s\n' "$output" >&2
        fail 'empty stdin should fail instead of being treated as a malformed draft'
    fi
    printf '%s\n' "$output" | grep -F 'ERR stdin response draft is empty' >/dev/null || fail 'empty stdin error should be explicit'
}

run_unclosed_stdin_times_out() {
    fifo=$(mktemp -u "${TMPDIR:-/tmp}/bigos-final-report-test-fifo.XXXXXX")
    mkfifo "$fifo"
    cleanup() {
        rm -f "$fifo" "$fifo.out"
        [ -z "${writer_pid:-}" ] || kill "$writer_pid" 2>/dev/null || true
    }
    trap cleanup EXIT INT TERM

    (
        exec 3> "$fifo"
        printf '%s\n' '**1. 执行结果**' >&3
        sleep 6
        exec 3>&-
    ) &
    writer_pid=$!

    if BIGOS_FINAL_REPORT_STDIN_TIMEOUT=1 sh "$script" "$project_root" - < "$fifo" > "$fifo.out" 2>&1; then
        cat "$fifo.out" >&2
        fail 'unclosed stdin should time out instead of hanging'
    fi
    grep -F 'ERR stdin response draft did not finish within 1s' "$fifo.out" >/dev/null || fail 'timeout error should be explicit'
}

# 校验诊断内容，防止负例因另一个无关错误而误过。
check_report_case() {
    expected=$1
    shift
    if output=$(printf '%s\n' "$@" | sh "$script" "$project_root" - 2>&1); then
        [ "$expected" = ok ] || fail "expected rejection: $expected"
        printf '%s\n' "$output" | grep -Fx 'response-check=ok' >/dev/null || fail "$output"
    else
        [ "$expected" != ok ] || fail "$output"
        printf '%s\n' "$output" | grep -F "ERR $expected" >/dev/null || fail "$output"
    fi
}

run_heading_cases() {
    first='## 1. 执行结果'
    second='## 2. 阶段进度'
    third='## 3. 下一步建议'
    check_report_case ok "$first" '1. 已验收' "$second" '1. 进度 80%' "$third" '1. 复查'
    check_report_case ok "$first" '1. git push 已完成' "$second" '2. 进度 12.5%' "$third" '1. 检查 pushState'
    check_report_case 'missing heading 1.' '1. 已验收' "$second" '80%' "$third"
    check_report_case 'missing heading 1.' '## 1. 临时草稿' "$second" '80%' "$third"
    check_report_case 'missing heading 2.' "$first" '2. 阶段进度已更新' '80%' "$third"
    check_report_case 'missing heading 3.' "$first" "$second" '80%' '3. 复查'
    check_report_case 'section 2 missing' "$first" '2. 测试结果' '90%' "$second" '尚未开始' "$third"
    check_report_case 'section 3 mentions' "$first" "$second" '80%' "$third" '1. git push origin main'
    check_report_case 'section 3 mentions' "$first" "$second" '80%' "$third" '1. 建议推送当前分支'
    check_report_case 'section 3 mentions' "$first" "$second" '80%' "$third" '2. 第二项' '3. 先执行 push'
    check_report_case 'missing heading 1.' '```md' "$first" '```' "$second" '80%' "$third"
    check_report_case 'section 2 missing' "$first" "$second" '~~~' '100%' '~~~' "$third"
    check_report_case 'section 3 mentions' "$first" "$second" '80%' "$third" '```sh' 'git push' '```'
    check_report_case ok '1. 执行结果' '2. 阶段进度' '1. 进度 50%' '3. 下一步建议' '1. 复验'
}

run_good_stdin
run_heading_cases
run_empty_stdin_fails
run_unclosed_stdin_times_out

echo 'check-final-report tests passed'
