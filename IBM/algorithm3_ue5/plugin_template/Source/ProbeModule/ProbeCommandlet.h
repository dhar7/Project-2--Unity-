#pragma once

#include "Commandlets/Commandlet.h"
#include "ProbeCommandlet.generated.h"

// TriggerPipeline(IMPORT): imports one asset from an external source file, then reimports it,
// so both import- and reimport-context delegates (FEditorDelegates::OnAssetPreImport/
// OnAssetPostImport/OnAssetReimport) get exercised in a single headless run.
UCLASS()
class UProbeImportCommandlet : public UCommandlet
{
	GENERATED_BODY()
public:
	virtual int32 Main(const FString& Params) override;
};
