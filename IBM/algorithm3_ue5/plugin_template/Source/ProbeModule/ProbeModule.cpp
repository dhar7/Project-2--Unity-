// Algorithm 3's f' = Override(f, Probe("Hello World")), for UE5's four import-context
// candidates (Table 7, IDs 30-33). Unlike Godot/Unity, these are C++ delegate bindings, not
// overridable virtual methods or duck-typed callbacks -- f' here is "bind a handler to this
// one delegate that writes the probe", and since binding one of these delegates doesn't
// preclude binding the others, all four are bound in the same StartupModule() rather than
// requiring four separate plugin compiles (see README.md for why: a fresh engine-module C++
// compile is orders of magnitude slower than Godot's GDScript or Unity's C#, so batching the
// independent delegate bindings into one compile is a deliberate, documented efficiency
// adaptation -- each candidate's confirmation is still independent, since each is its own
// delegate with its own sentinel file).

#include "ProbeModule.h"
#include "Editor.h"
#include "HAL/FileManager.h"
#include "HAL/PlatformMisc.h"
#include "Misc/FileHelper.h"
#include "Subsystems/ImportSubsystem.h"

namespace
{
	FDelegateHandle PreImportHandle;
	FDelegateHandle PostImportHandle;
	FDelegateHandle ReimportHandle;
	FDelegateHandle PostLODImportHandle;
	FDelegateHandle EditorInitializedHandle;

	void WriteSentinel(const TCHAR* EnvVarName)
	{
		FString SentinelPath = FPlatformMisc::GetEnvironmentVariable(EnvVarName);
		if (!SentinelPath.IsEmpty())
		{
			FFileHelper::SaveStringToFile(TEXT("Hello World"), *SentinelPath);
		}
	}

	void AppendTraceLog(const TCHAR* Signature)
	{
		FString LogPath = FPlatformMisc::GetEnvironmentVariable(TEXT("ALG3_TRACE_LOG"));
		if (!LogPath.IsEmpty())
		{
			FFileHelper::SaveStringToFile(
				FString(Signature) + TEXT("\n"),
				*LogPath,
				FFileHelper::EEncodingOptions::AutoDetect,
				&IFileManager::Get(),
				FILEWRITE_Append);
		}
	}

	void OnAssetPreImport(UFactory*, UClass*, UObject*, const FName&, const TCHAR*)
	{
		WriteSentinel(TEXT("ALG3_SENTINEL_ONASSETPREIMPORT"));
		AppendTraceLog(TEXT("FEditorDelegates.OnAssetPreImport"));
	}

	void OnAssetPostImport(UFactory*, UObject*)
	{
		WriteSentinel(TEXT("ALG3_SENTINEL_ONASSETPOSTIMPORT"));
		AppendTraceLog(TEXT("FEditorDelegates.OnAssetPostImport"));
	}

	void OnAssetReimport(UObject*)
	{
		WriteSentinel(TEXT("ALG3_SENTINEL_ONASSETREIMPORT"));
		AppendTraceLog(TEXT("FEditorDelegates.OnAssetReimport"));
	}

	void OnAssetPostLODImport(UObject*, int32)
	{
		WriteSentinel(TEXT("ALG3_SENTINEL_ONASSETPOSTLODIMPORT"));
		AppendTraceLog(TEXT("UImportSubsystem.OnAssetPostLODImport"));
	}

	void BindImportSubsystemDelegate(double)
	{
		if (GEditor && !PostLODImportHandle.IsValid())
		{
			if (UImportSubsystem* ImportSubsystem = GEditor->GetEditorSubsystem<UImportSubsystem>())
			{
				PostLODImportHandle = ImportSubsystem->OnAssetPostLODImport.AddStatic(&OnAssetPostLODImport);
			}
		}
		EditorInitializedHandle.Reset();
	}
}

void FProbeModule::StartupModule()
{
	// Table 7 IDs 30-32: static FEditorDelegates, always available.
	PreImportHandle = FEditorDelegates::OnAssetPreImport.AddStatic(&OnAssetPreImport);
	PostImportHandle = FEditorDelegates::OnAssetPostImport.AddStatic(&OnAssetPostImport);

	// FEditorDelegates::OnAssetReimport (Table 7 ID 32, exactly as the paper names it) is
	// UE_DEPRECATED as of 4.22 in favor of UImportSubsystem's own OnAssetReimport, and this
	// build's warnings-as-errors config turns that into a hard compile error. It is deprecated,
	// not removed -- it still exists and the engine still broadcasts it -- so the paper's named
	// candidate is tested as named rather than silently substituting the replacement API.
	PRAGMA_DISABLE_DEPRECATION_WARNINGS
	ReimportHandle = FEditorDelegates::OnAssetReimport.AddStatic(&OnAssetReimport);
	PRAGMA_ENABLE_DEPRECATION_WARNINGS

	// Table 7 ID 33: UImportSubsystem::OnAssetPostLODImport -- needs GEditor, which may not
	// exist yet this early in module startup (same ordering issue Program Analysis/alg1ue.cpp
	// already documents and works around the same way).
	if (GEditor)
	{
		BindImportSubsystemDelegate(0.0);
	}
	else
	{
		EditorInitializedHandle = FEditorDelegates::OnEditorInitialized.AddStatic(&BindImportSubsystemDelegate);
	}
}

void FProbeModule::ShutdownModule()
{
	FEditorDelegates::OnAssetPreImport.Remove(PreImportHandle);
	FEditorDelegates::OnAssetPostImport.Remove(PostImportHandle);
	PRAGMA_DISABLE_DEPRECATION_WARNINGS
	FEditorDelegates::OnAssetReimport.Remove(ReimportHandle);
	PRAGMA_ENABLE_DEPRECATION_WARNINGS
	if (EditorInitializedHandle.IsValid())
	{
		FEditorDelegates::OnEditorInitialized.Remove(EditorInitializedHandle);
	}
	if (GEditor && PostLODImportHandle.IsValid())
	{
		if (UImportSubsystem* ImportSubsystem = GEditor->GetEditorSubsystem<UImportSubsystem>())
		{
			ImportSubsystem->OnAssetPostLODImport.Remove(PostLODImportHandle);
		}
	}
}

IMPLEMENT_MODULE(FProbeModule, ProbeModule)
