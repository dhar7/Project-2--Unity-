#pragma once

#include "CoreMinimal.h"
#include "Subsystems/EditorSubsystem.h"
#include "A6ImportDemoSubsystem.generated.h"

class UFactory;

UCLASS()
class A6EDITOR_API UA6ImportDemoSubsystem : public UEditorSubsystem
{
    GENERATED_BODY()

public:
    virtual void Initialize(FSubsystemCollectionBase& Collection) override;
    virtual void Deinitialize() override;

private:
    FDelegateHandle ImportDelegateHandle;
    void OnAssetPostImport(UFactory* Factory, UObject* ImportedAsset);
};
