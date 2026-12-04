#include "Editor.h"
#include "Factories/Factory.h"
#include "HAL/PlatformStackWalk.h"
#include "Subsystems/ImportSubsystem.h"

namespace
{
    FDelegateHandle ImportDelegateHandle;
    FDelegateHandle BuildDelegateHandle;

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

    void OnLightingBuildStarted()
    {
        CaptureTrace(TEXT("BUILD"));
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
            if (UImportSubsystem* ImportSubsystem = GEditor->GetEditorSubsystem<UImportSubsystem>())
            {
                ImportDelegateHandle = ImportSubsystem->OnAssetPostImport.AddStatic(&OnAssetPostImport);
            }
        }

        BuildDelegateHandle = FEditorDelegates::OnLightingBuildStarted.AddStatic(&OnLightingBuildStarted);
    }

    void Unregister()
    {
        if (GEditor && ImportDelegateHandle.IsValid())
        {
            if (UImportSubsystem* ImportSubsystem = GEditor->GetEditorSubsystem<UImportSubsystem>())
            {
                ImportSubsystem->OnAssetPostImport.Remove(ImportDelegateHandle);
            }
            ImportDelegateHandle.Reset();
        }

        if (BuildDelegateHandle.IsValid())
        {
            FEditorDelegates::OnLightingBuildStarted.Remove(BuildDelegateHandle);
            BuildDelegateHandle.Reset();
        }
    }
}
