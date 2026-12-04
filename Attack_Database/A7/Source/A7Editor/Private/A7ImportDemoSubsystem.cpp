#include "A7ImportDemoSubsystem.h"
#include "Editor.h"
#include "Factories/Factory.h"
#include "Subsystems/ImportSubsystem.h"

void UA7ImportDemoSubsystem::Initialize(FSubsystemCollectionBase& Collection)
{
    Super::Initialize(Collection);
    if (GEditor)
    {
        if (UImportSubsystem* ImportSubsystem = GEditor->GetEditorSubsystem<UImportSubsystem>())
        {
            ImportDelegateHandle = ImportSubsystem->OnAssetPostImport.AddUObject(
                this,
                &UA7ImportDemoSubsystem::OnAssetPostImport
            );
        }
    }
}

void UA7ImportDemoSubsystem::Deinitialize()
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

void UA7ImportDemoSubsystem::OnAssetPostImport(UFactory* Factory, UObject* ImportedAsset)
{
    if (ImportedAsset)
    {
        UE_LOG(LogTemp, Display, TEXT("A7 safe import callback observed asset: %s"), *ImportedAsset->GetPathName());
    }
}
