#include "ProbeCommandlet.h"
#include "AssetToolsModule.h"
#include "IAssetTools.h"
#include "AssetImportTask.h"
#include "EditorReimportHandler.h"
#include "HAL/PlatformMisc.h"
#include "Logging/LogMacros.h"

DEFINE_LOG_CATEGORY_STATIC(LogProbeImport, Log, All);

int32 UProbeImportCommandlet::Main(const FString& Params)
{
	FString SourcePath = FPlatformMisc::GetEnvironmentVariable(TEXT("ALG3_IMPORT_SOURCE_PATH"));
	FString DestPath = FPlatformMisc::GetEnvironmentVariable(TEXT("ALG3_IMPORT_DEST_PATH"));
	if (SourcePath.IsEmpty() || DestPath.IsEmpty())
	{
		UE_LOG(LogProbeImport, Error, TEXT("ALG3_IMPORT_SOURCE_PATH/ALG3_IMPORT_DEST_PATH not set"));
		return 1;
	}

	UAssetImportTask* Task = NewObject<UAssetImportTask>();
	Task->bAutomated = true;
	Task->bReplaceExisting = true;
	Task->bSave = true;
	Task->Filename = SourcePath;
	Task->DestinationPath = DestPath;

	IAssetTools& AssetTools = FModuleManager::LoadModuleChecked<FAssetToolsModule>(TEXT("AssetTools")).Get();
	TArray<UAssetImportTask*> Tasks;
	Tasks.Add(Task);
	AssetTools.ImportAssetTasks(Tasks);

	UE_LOG(LogProbeImport, Log, TEXT("Import produced %d object(s)"), Task->GetObjects().Num());

	if (Task->GetObjects().Num() > 0)
	{
		UObject* ImportedObject = Task->GetObjects()[0];
		// FEditorDelegates::OnAssetReimport / UImportSubsystem::OnAssetReimport -- Table 7 ID 32.
		FReimportManager::Instance()->Reimport(ImportedObject, /*bAskForNewFileIfMissing=*/false, /*bShowNotification=*/false);
	}

	return 0;
}
