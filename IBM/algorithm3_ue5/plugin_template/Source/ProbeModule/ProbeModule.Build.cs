using UnrealBuildTool;

public class ProbeModule : ModuleRules
{
	public ProbeModule(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;

		PublicDependencyModuleNames.AddRange(new string[] {
			"Core", "CoreUObject", "Engine",
		});

		PrivateDependencyModuleNames.AddRange(new string[] {
			"UnrealEd", "AssetTools", "EditorSubsystem", "Projects", "InterchangeEngine",
		});
	}
}
