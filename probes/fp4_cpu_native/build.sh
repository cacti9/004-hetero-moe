set -euo pipefail
c=/src/src/kernels/cpu
flags=(-I/src/include -I/src/src -O3 -DNDEBUG -ffunction-sections -fdata-sections)
a2=(-mavx2 -mfma -mf16c -mno-avx512f)
a5=(-mavx512f -mavx512bw -mavx512vl -mavx512dq -mavx512vnni -mf16c -mfma)
if [[ ${1:-} != test ]]; then
  gcc -std=gnu11 "${flags[@]}" -ffp-contract=off -c "$c/ggml/ggml_quants.c" -o quant.o
  for isa in avx2 avx512; do
    more=("${a2[@]}")
    if [[ $isa == avx512 ]]; then more=("${a5[@]}" -mavx512vbmi); fi
    for sym in ggml_get_type_traits_cpu ggml_vec_dot_mxfp8_q8_0_scalar ggml_mxfp8_q8_0_prep ggml_mxfp8_q8_0_rows; do more+=("-D$sym=${sym}_$isa"); done
    gcc -std=gnu11 "${flags[@]}" "${more[@]}" -c "$c/ggml/ggml_cpu_dots.c" -o "$isa.o"
  done
  for file in "$c"/{native_expert,expert_layout,ggml/ggml_cpu_dispatch,expert,mxfp4_avx*,iq*avx*,nvfp4_avx*,kq_avx2*,exl3_cpu,exl3_avx*,stq_pair_cpu,stq_pair_avx*}.cpp /src/src/platform/cpu.cpp; do
    name=${file##*/}
    case $name in
      iq*novbmi*|mxfp4_avx512*|exl3_avx512*|stq_pair_avx512*) more=("${a5[@]}" -mno-avx512vbmi -mbmi2);;
      *avx512*|expert.cpp) more=("${a5[@]}" -mavx512vbmi -mbmi2);;
      *vnni_int8*|nvfp4_avx2_vnni*) more=("${a2[@]}" -mavxvnniint8);;
      *vnni*|*dpbusd*) more=("${a2[@]}" -mavxvnni -mbmi2);;
      *avx2*) more=("${a2[@]}");;
      *) more=();;
    esac
    echo "$name"
    g++ -std=c++20 "${flags[@]}" "${more[@]}" -c "$file" -o "$name.o"
  done
  [[ ${1:-} != build ]] || exit 0
fi
bash /probe/check.sh
