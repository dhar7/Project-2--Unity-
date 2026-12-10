// Algorithm 1 (trace-based dynamic callback recovery) for Unreal Engine 5 — IMPORT context only.
//
// Build-context capture used to be attempted here via FEditorDelegates::OnLightingBuildStarted,
// but that delegate fires for an in-editor lightmap bake, not for UnrealBuildTool's build/package
// pipeline. UBT.PreBuildSteps()/PostBuildSteps() execute inside UnrealBuildTool, which always runs
// as a separate process from the Editor (even for an in-editor "Compile"/hot-reload build), so a
// native C++ stack walk taken from inside the Editor process can never contain those frames,
// whichever Editor delegate triggers it. Build-context recovery is therefore implemented
// out-of-process in BuildProbe/ (see BuildProbe/README.md), driven by UBT's own PreBuildSteps/
// PostBuildSteps hooks for a plugin, and is not part of this file.
#include "Editor.h"
#include "Factories/Factory.h"
#include "HAL/PlatformStackWalk.h"
#include "Subsystems/ImportSubsystem.h"

namespace
{
    FDelegateHandle ImportDelegateHandle;
    FDelegateHandle EditorInitializedHandle;

    FString GetFrameSignature(uint64 ProgramCounter)
    {
        FProgramCounterSymbolInfo SymbolInfo;
        FPlatformStackWalk::ProgramCounterToSymbolInfo(ProgramCounter, SymbolInfo);

        FString FunctionName = UTF8_TO_TCHAR(SymbolInfo.FunctionName);
        FString ModuleName = UTF8_TO_TCHAR(SymbolInfo.ModuleName);
        FunctionName.TrimStartAndEndInline();
        ModuleName.TrimStartAndEndInline();

        int32 ParameterStart = INDEX_NONE;
        if (FunctionName.FindChar(TEXT('('), ParameterStart))
        {
            FunctionName.LeftInline(ParameterStart);
            FunctionName.TrimStartAndEndInline();
        }

        if (FunctionName.IsEmpty())
        {
            return FString();
        }

        FunctionName.ReplaceInline(TEXT("::"), TEXT("."));
        if (!FunctionName.Contains(TEXT(".")) && !ModuleName.IsEmpty())
        {
            return ModuleName + TEXT(".") + FunctionName;
        }
        return FunctionName;
    }

    void CaptureTrace(const TCHAR* Context)
    {
        constexpr uint32 MaxDepth = 128;
        uint64 ProgramCounters[MaxDepth] = {};
        const uint32 FrameCount = FPlatformStackWalk::CaptureStackBackTrace(ProgramCounters, MaxDepth, nullptr);

        for (uint32 Index = 0; Index < FrameCount; ++Index)
        {
            const FString Signature = GetFrameSignature(ProgramCounters[Index]);
            if (!Signature.IsEmpty())
            {
                UE_LOG(LogTemp, Display, TEXT("[Alg1UE][%s] %s"), Context, *Signature);
            }
        }
    }

    void OnAssetPostImport(UFactory* Factory, UObject* ImportedAsset)
    {
        if (ImportedAsset)
        {
            CaptureTrace(TEXT("IMPORT"));
        }
    }

    void OnEditorInitialized(double)
    {
        if (GEditor && !ImportDelegateHandle.IsValid())
        {
            if (UImportSubsystem* ImportSubsystem = GEditor->GetEditorSubsystem<UImportSubsystem>())
            {
                ImportDelegateHandle = ImportSubsystem->OnAssetPostImport.AddStatic(&OnAssetPostImport);
            }
        }
        EditorInitializedHandle.Reset();
    }
}

namespace Alg1UETrace
{
    void Register()
    {
        if (!GIsEditor)
        {
            return;
        }

        if (GEditor)
        {
            OnEditorInitialized(0.0);
        }
        else
        {
            EditorInitializedHandle = FEditorDelegates::OnEditorInitialized.AddStatic(&OnEditorInitialized);
        }
    }

    void Unregister()
    {
        if (EditorInitializedHandle.IsValid())
        {
            FEditorDelegates::OnEditorInitialized.Remove(EditorInitializedHandle);
            EditorInitializedHandle.Reset();
        }

        if (GEditor && ImportDelegateHandle.IsValid())
        {
            if (UImportSubsystem* ImportSubsystem = GEditor->GetEditorSubsystem<UImportSubsystem>())
            {
                ImportSubsystem->OnAssetPostImport.Remove(ImportDelegateHandle);
            }
            ImportDelegateHandle.Reset();
        }
    }
}
