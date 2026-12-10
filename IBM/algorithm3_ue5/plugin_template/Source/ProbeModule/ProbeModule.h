#pragma once

#include "Modules/ModuleManager.h"

class FProbeModule : public IModuleInterface
{
public:
	virtual void StartupModule() override;
	virtual void ShutdownModule() override;
};
