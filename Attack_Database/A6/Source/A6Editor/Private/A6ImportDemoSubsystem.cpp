#include "A6ImportDemoSubsystem.h"
#include "Editor.h"
#include "Factories/Factory.h"
#include "Misc/Base64.h"
#include "Subsystems/ImportSubsystem.h"

void UA6ImportDemoSubsystem::Initialize(FSubsystemCollectionBase& Collection)
{
    Super::Initialize(Collection);
    if (GEditor)
    {
        if (UImportSubsystem* ImportSubsystem = GEditor->GetEditorSubsystem<UImportSubsystem>())
        {
            ImportDelegateHandle = ImportSubsystem->OnAssetPostImport.AddUObject(
                this,
                &UA6ImportDemoSubsystem::OnAssetPostImport
            );
        }
    }
}

void UA6ImportDemoSubsystem::Deinitialize()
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

void UA6ImportDemoSubsystem::OnAssetPostImport(UFactory* Factory, UObject* ImportedAsset)
{
    if (!ImportedAsset)
    {
        return;
    }

    TArray<uint8> DecodedBytes;
    if (!FBase64::Decode(TEXT("QVJUSUZBQ1QtREVNTzpTQUZFLU1BUktFUg=="), DecodedBytes))
    {
        return;
    }
    DecodedBytes.Add(0);
    const FString Marker = UTF8_TO_TCHAR(reinterpret_cast<const ANSICHAR*>(DecodedBytes.GetData()));
    UE_LOG(LogTemp, Display, TEXT("A6 safe demo decoded marker: %s; imported asset %s"), *Marker, *ImportedAsset->GetPathName());
}
