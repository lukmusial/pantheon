using UnrealBuildTool;

public class Colosseum : ModuleRules
{
	public Colosseum(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
		PublicDependencyModuleNames.AddRange(new string[] { "Core", "CoreUObject", "Engine", "InputCore", "EnhancedInput", "RenderCore", "RHI", "Renderer",
			"AudioMixer", "AudioMixerCore", "AudioExtensions", "SignalProcessing", "PhysicsCore", "PhysicsControl", "Monuments", "GeometryCache", "Niagara" });
	}
}
