#include "gsq348.hpp"
int main(int argc,char** argv){
    using namespace gsq348;
    check(argc==2);
    char mode=argv[1][0];
    begin(mode=='o'?nullptr:mode=='a'?"00":"0",mode!='b');
    int32_t ids[]={3,4,5,6,7,8};float x[5120]={1.f};
    for(int i=0;i<128;++i){
        start(i+(mode=='p'));
        for(int j=0;j<40 && active();++j){
            if(mode=='d') ids[1]=3;
            if(mode=='z') x[0]=0;
            visit(j+(mode=='l'),mode!='g',ids,x,[mode](float* dst){
                for(int k=0;k<6;k++)dst[k]=mode=='w'?.2f:.25f;
                return mode!='t';
            });
        }
        if(mode=='f')finish();
        end();
    }
    finish();
    if(mode=='r') finish();
}
