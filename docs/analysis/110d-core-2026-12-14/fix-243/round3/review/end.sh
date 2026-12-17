set -eu
n=$1
i=$((n-1))
do-compute push "$n" ends.py /scratch/final/
do-compute run "$n" "cd final && sed -i '/^with ThreadPoolExecutor/,$ d' stream.py && python3 ends.py $i >results/end$i.jsonl 2>results/markers$i.log"
do-compute pull "$n" /scratch/final/results/ ./
