#include "ProbeCommandlet.h"
#include "AssetToolsModule.h"
#include "IAssetTools.h"
#include "AssetImportTask.h"
#include "EditorReimportHandler.h"
#include "Factories/TextureFactory.h"
#include "FbxMeshUtils.h"
#include "Engine/StaticMesh.h"
#include "InterchangeManager.h"
#include "HAL/PlatformMisc.h"
#include "HAL/IConsoleManager.h"
#include "HAL/FileManager.h"
#include "Misc/FileHelper.h"
#include "Logging/LogMacros.h"
#include "Editor.h"
#include "Subsystems/ImportSubsystem.h"

DEFINE_LOG_CATEGORY_STATIC(LogProbeImport, Log, All);

namespace
{
	void OnProbePostLODImport(UObject*, int32)
	{
		FString SentinelPath = FPlatformMisc::GetEnvironmentVariable(TEXT("ALG3_SENTINEL_ONASSETPOSTLODIMPORT"));
		if (!SentinelPath.IsEmpty())
		{
			FFileHelper::SaveStringToFile(TEXT("Hello World"), *SentinelPath);
		}
		FString LogPath = FPlatformMisc::GetEnvironmentVariable(TEXT("ALG3_TRACE_LOG"));
		if (!LogPath.IsEmpty())
		{
			FFileHelper::SaveStringToFile(
				TEXT("UImportSubsystem.OnAssetPostLODImport\n"),
				*LogPath,
				FFileHelper::EEncodingOptions::AutoDetect,
				&IFileManager::Get(),
				FILEWRITE_Append);
		}
	}
}

int32 UProbeImportCommandlet::Main(const FString& Params)
{
	if (GEditor)
	{
		if (UImportSubsystem* ImportSubsystem = GEditor->GetEditorSubsystem<UImportSubsystem>())
		{
			ImportSubsystem->OnAssetPostLODImport.AddStatic(&OnProbePostLODImport);
		}
	}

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
	Task->Factory = NewObject<UTextureFactory>();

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

	FString MeshPath = FPlatformMisc::GetEnvironmentVariable(TEXT("ALG3_IMPORT_MESH_PATH"));
	FString MeshDestPath = FPlatformMisc::GetEnvironmentVariable(TEXT("ALG3_IMPORT_MESH_DEST_PATH"));
	if (!MeshPath.IsEmpty() && !MeshDestPath.IsEmpty())
	{
		UAssetImportTask* MeshTask = NewObject<UAssetImportTask>();
		MeshTask->bAutomated = true;
		MeshTask->bReplaceExisting = true;
		MeshTask->bSave = true;
		MeshTask->Filename = MeshPath;
		MeshTask->DestinationPath = MeshDestPath;

		TArray<UAssetImportTask*> MeshTasks;
		MeshTasks.Add(MeshTask);
		AssetTools.ImportAssetTasks(MeshTasks);

		UE_LOG(LogProbeImport, Log, TEXT("Mesh import produced %d object(s)"), MeshTask->GetObjects().Num());

		if (MeshTask->GetObjects().Num() > 0)
		{
			if (UStaticMesh* BaseStaticMesh = Cast<UStaticMesh>(MeshTask->GetObjects()[0]))
			{
				if (IConsoleVariable* DisablePopupCVar = IConsoleManager::Get().FindConsoleVariable(TEXT("MessageLog.DisablePopup")))
				{
					DisablePopupCVar->Set(true);
				}
				FStaticMeshSourceModel& LODSourceModel = BaseStaticMesh->AddSourceModel();
				LODSourceModel.SourceImportFilename = MeshPath;
				UE::Interchange::FScopedInterchangeImportEnableState ScopedDisableInterchange(false);
				FbxMeshUtils::ImportMeshLODDialog(BaseStaticMesh, BaseStaticMesh->GetNumSourceModels() - 1, true, false);
			}
		}
	}

	return 0;
}
