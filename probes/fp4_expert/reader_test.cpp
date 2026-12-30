#include "kernels/reader_g8d8.cpp"
#include <iostream>
int main(){
    using namespace sim;
    for(unsigned nt:{72,160}) for(unsigned n=0;n<nt;++n){
        unsigned kt=nt==72?160:72;
        args={1024,2048,n,kt,nt};
        k=slot=cb=barriers=pushes=0;
        kernel_main();
        need(!slot && !cb && k==kt && barriers==kt/8 && pushes==kt/4);
    }
    std::cout<<"232 reader traces, B stride "<<page<<" passed\n";
}
