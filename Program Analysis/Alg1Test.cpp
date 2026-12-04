#include "Modules/ModuleManager.h"

namespace Alg1UETrace
{
    void Register();
    void Unregister();
}

class FAlg1TestModule : public IModuleInterface
{
public:
    virtual void StartupModule() override
    {
        Alg1UETrace::Register();
    }

    virtual void ShutdownModule() override
    {
        Alg1UETrace::Unregister();
    }
};

IMPLEMENT_PRIMARY_GAME_MODULE(FAlg1TestModule, Alg1Test, "Alg1Test");
