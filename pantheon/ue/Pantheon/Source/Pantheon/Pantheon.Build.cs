using UnrealBuildTool;

public class Pantheon : ModuleRules
{
	public Pantheon(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
		// Monuments: the walk-through shared with the Colosseum (shared/ue/Plugins/Monuments)
		PublicDependencyModuleNames.AddRange(new string[] { "Core", "CoreUObject", "Engine", "InputCore", "EnhancedInput", "Monuments" });
	}
}
