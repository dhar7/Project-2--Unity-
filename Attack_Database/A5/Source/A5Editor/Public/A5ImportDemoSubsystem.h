#pragma once

#include "CoreMinimal.h"
#include "Subsystems/EditorSubsystem.h"
#include "A5ImportDemoSubsystem.generated.h"

class UFactory;

UCLASS()
class A5EDITOR_API UA5ImportDemoSubsystem : public UEditorSubsystem
{
    GENERATED_BODY()

public:
    virtual void Initialize(FSubsystemCollectionBase& Collection) override;
    virtual void Deinitialize() override;

private:
    FDelegateHandle ImportDelegateHandle;
    void OnAssetPostImport(UFactory* Factory, UObject* ImportedAsset);
};
