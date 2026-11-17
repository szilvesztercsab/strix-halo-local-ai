#!/bin/bash
b=$(awk '/SwapFree/{f=$2}/SwapTotal/{t=$2}END{print t-f}' /proc/meminfo)
while [ ! -f done ]; do
 s=$(awk '/SwapFree/{f=$2}/SwapTotal/{t=$2}END{print t-f}' /proc/meminfo); a=$(awk '/MemAvailable/{print $2}' /proc/meminfo)
 if [ $((s-b)) -gt 2097152 ] || [ $a -lt 6291456 ]; then pkill -x llama-bench; pkill -x llama-server; touch trip; exit; fi
 sleep 2; done
