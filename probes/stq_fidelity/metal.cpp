#include <tt-metalium/data_formats/bfloat2.hpp>
#include <tt-metalium/data_formats/bfloat4.hpp>
#include <fstream>
#include <vector>
#include <stdexcept>
#include <string>
#include <sys/prctl.h>
#include <cstdlib>
int main(int argc,char** argv) {
 if(argc!=4 || !std::getenv("TT_METAL_MOCK_CLUSTER_DESC_PATH") || prctl(PR_SET_DUMPABLE,0L,0L,0L,0L)) return 1;
 std::ifstream in(argv[1],std::ios::binary|std::ios::ate); auto n=in.tellg();
 if(n<=0 || n%4096) throw std::runtime_error("invalid tile input");
 std::vector<float> v(size_t(n)/4); in.seekg(0); if(!in.read((char*)v.data(),n)) return 2;
 std::vector<uint32_t> p; std::vector<float> u;
 if(std::string(argv[3])=="2") {p=pack_as_bfp2_tiles<float>(v,true,false); u=unpack_bfp2_tiles_into_float_vec(p,true,false);}
 else if(std::string(argv[3])=="4") {p=pack_as_bfp4_tiles<float>(v,true,false); u=unpack_bfp4_tiles_into_float_vec(p,true,false);} else return 3;
 std::ofstream po(std::string(argv[2])+".packed",std::ios::binary), uo(std::string(argv[2])+".f32",std::ios::binary);
 po.write((char*)p.data(),p.size()*4); uo.write((char*)u.data(),u.size()*4); if(!po||!uo) return 4;
}
