using UnrealBuildTool;

public class FlipMetalFix : ModuleRules
{
	public FlipMetalFix(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
		PrivateDependencyModuleNames.AddRange(new string[] {
			"Core", "CoreUObject", "Engine", "RenderCore", "RHI", "Niagara", "NiagaraCore", "NiagaraShader", "VectorVM"
		});
	}
}
