#include "A5ImportDemoSubsystem.h"
#include "Editor.h"
#include "Factories/Factory.h"
#include "Subsystems/ImportSubsystem.h"

void UA5ImportDemoSubsystem::Initialize(FSubsystemCollectionBase& Collection)
{
    Super::Initialize(Collection);
    if (GEditor)
    {
        if (UImportSubsystem* ImportSubsystem = GEditor->GetEditorSubsystem<UImportSubsystem>())
        {
            ImportDelegateHandle = ImportSubsystem->OnAssetPostImport.AddUObject(
                this,
                &UA5ImportDemoSubsystem::OnAssetPostImport
            );
        }
    }
}

void UA5ImportDemoSubsystem::Deinitialize()
{
    if (GEditor)
    {
        if (UImportSubsystem* ImportSubsystem = GEditor->GetEditorSubsystem<UImportSubsystem>())
        {
            ImportSubsystem->OnAssetPostImport.Remove(ImportDelegateHandle);
        }
    }
    Super::Deinitialize();
}

void UA5ImportDemoSubsystem::OnAssetPostImport(UFactory* Factory, UObject* ImportedAsset)
{
    if (!ImportedAsset)
    {
        return;
    }
    UE_LOG(LogTemp, Display, TEXT("A5 safe demo: synthetic input marker DEMO_KEY_A; imported asset %s"), *ImportedAsset->GetPathName());
}
