// Experimental CAXA 2024 x64. Manual command; never uses the active drawing.
#include <afxwin.h>
#include <afxext.h>
#include <afxole.h>
#include <afxdllx.h>
#include <map>
#include <memory>
#include <sstream>
#include <fstream>
#include <filesystem>
#include <cmath>
#include "CRxDefine.h"
#include "rxdict.h"
#include "crxcmd.h"
#include "crxEntryPoint.h"
#include "CRxExtensionModule.h"
#include "dbents.h"
#include "dbapserv.h"
#include "dbsymtb.h"
#include "dbdim.h"
#include "crxed.h"
#include "crxutcds.h"
CRX_IMPLEMENT_EXTENSION_MODULE(moduleEA)
extern "C" BOOL WINAPI DllMain(HINSTANCE h,DWORD reason,LPVOID){
    if(reason==DLL_PROCESS_ATTACH){_hdllInstance=h; moduleEA.AttachInstance(h);}
    if(reason==DLL_PROCESS_DETACH)moduleEA.DetachInstance();
    return TRUE;
}
namespace fs=std::filesystem;
static void require(bool yes){if(!yes)throw 1;}
static void ok(CDraft::ErrorStatus status){require(status==CDraft::eOk);}
template<class T> struct Opened {
    T* p=nullptr;
    ~Opened(){if(p)p->close();}
};
static void model(CRxDbDatabase& db,Opened<CRxDbBlockTableRecord>& m,CRxDb::OpenMode mode){
    Opened<CRxDbBlockTable> t;
    ok(db.getSymbolTable(t.p,CRxDb::kForRead));
    ok(t.p->getAt(CRXDB_MODEL_SPACE,m.p,mode));
}
static double number(std::istream& in){
    double x; require(bool(in>>x)&&std::isfinite(x)&&std::abs(x)<2000);return x;
}
static CRxGePoint3d point(std::istream& in){
    double x=number(in),y=number(in);return CRxGePoint3d(x,y,0);
}
static CRxDbEntity* parse(std::istream& in,char kind){
    auto p=point(in);
    if(kind=='L')return new CRxDbLine(p,point(in));
    if(kind=='D'){auto q=point(in);return new CRxDbAlignedDimension(p,q,point(in));}
    double r=number(in); require(r>0);
    if(kind=='C')return new CRxDbCircle(p,CRxGeVector3d(0,0,1),r);
    if(kind=='A'){double a=number(in);return new CRxDbArc(p,r,a,number(in));}
    require(kind=='T');
    std::string hex;in>>hex;
    require(!hex.empty()&&hex.size()<=640&&hex.size()%4==0&&hex.find_first_not_of("0123456789abcdef")==std::string::npos);
    std::wstring text;
    for(size_t i=0;i<hex.size();i+=4){
        auto c=std::stoi(hex.substr(i,4),nullptr,16);require(c>=32);text+=wchar_t(c);
    }
    return new CRxDbText(p,text.c_str(),CRxDbObjectId::kNull,r);
}
static void populate(CRxDbDatabase& db,std::istream& in,int count){
    Opened<CRxDbBlockTableRecord> m;model(db,m,CRxDb::kForWrite);
    Opened<CRxDbLayerTable> layers;ok(db.getSymbolTable(layers.p,CRxDb::kForWrite));
    std::map<std::string,CRxDbObjectId> ids;
    for(int i=0;i<count;++i){
        char k;std::string name;
        require(bool(in>>k>>name)&&name.size()<=48&&name.find_first_not_of("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_.-")==std::string::npos);
        if(!ids.count(name)){
            std::wstring w(name.begin(),name.end());
            CRxDbObjectId id;
            if(layers.p->getAt(w.c_str(),id)!=CDraft::eOk){
                auto rec=std::make_unique<CRxDbLayerTableRecord>();
                ok(rec->setName(w.c_str()));ok(layers.p->add(id,rec.get()));rec.release()->close();
            }
            ids.emplace(name,id);
        }
        std::unique_ptr<CRxDbEntity> obj(parse(in,k));
        ok(m.p->appendAcDbEntity(obj.get()));
        Opened<CRxDbEntity> ent;ent.p=obj.release();
        ok(ent.p->setLayer(ids.at(name)));
    }
    std::string extra;require(!(in>>extra)&&in.eof());
}
static void trial(){
    try{
        CFileDialog dlg(TRUE,L"eap",nullptr,OFN_FILEMUSTEXIST|OFN_NOCHANGEDIR,L"EA plan|*.eap||");
        if(dlg.DoModal()!=IDOK)return;
        fs::path p(dlg.GetPathName().GetString());
        require(p.extension()==L".eap"&&p.wstring().find(L"\\\\")!=0&&fs::file_size(p)<4000000);
        std::ifstream in(p);std::string magic;int count;
        require(bool(in>>magic>>count)&&magic=="EA1"&&count>0&&count<=25000);
        auto dir=p;dir+=L".trial";
        auto file=dir/L"review.exb";
        if(MessageBoxW(nullptr,file.c_str(),L"Create experimental EXB?",MB_YESNO|MB_DEFBUTTON2)!=IDYES)return;
        require(fs::create_directory(dir));
        {
            CRxDbDatabase db(true,false);
            populate(db,in,count);ok(db.saveAs(file.c_str()));
        }
        CRxDbDatabase read(false,false);ok(read.readExbFile(file.c_str()));
        Opened<CRxDbBlockTableRecord> m;model(read,m,CRxDb::kForRead);
        CRxDbBlockTableRecordIterator* raw=nullptr;ok(m.p->newIterator(raw));
        std::unique_ptr<CRxDbBlockTableRecordIterator> it(raw);
        int found=0;
        while(!it->done()){
            Opened<CRxDbEntity> e;ok(it->getEntity(e.p,CRxDb::kForRead));
            require(++found<=count);it->step();
        }
        require(found==count);
        MessageBoxW(nullptr,file.c_str(),L"Reopened: entity count matched",MB_OK);
    }catch(...){MessageBoxW(nullptr,L"Trial failed. Quarantine any partial output.",L"EA",MB_OK);}
}
class EAApp:public CRxCrxApp{
public:
    void RegisterServerComponents() override {}
    CxRx::AppRetCode On_kInitAppMsg(void* p) override{
        auto r=CRxCrxApp::On_kInitAppMsg(p);
        crxedRegCmds->addCommand(L"EATrial",L"EATRIAL",L"EATRIAL",CRX_CMD_MODAL,trial);
        return r;
    }
    CxRx::AppRetCode On_kUnloadAppMsg(void* p) override{
        crxedRegCmds->removeGroup(L"EATrial");return CRxCrxApp::On_kUnloadAppMsg(p);
    }
};
IMPLEMENT_CRX_ENTRYPOINT(EAApp)
