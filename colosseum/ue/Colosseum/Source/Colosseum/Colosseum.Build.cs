using UnrealBuildTool;

public class Colosseum : ModuleRules
{
	public Colosseum(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
		PublicDependencyModuleNames.AddRange(new string[] { "Core", "CoreUObject", "Engine", "InputCore", "EnhancedInput", "RenderCore", "RHI", "Renderer",
			"AudioMixer", "AudioMixerCore", "AudioExtensions", "SignalProcessing", "PhysicsCore", "PhysicsControl", "Monuments", "GeometryCache", "Niagara" });
		// the browser version: the page bridge's ready (AColosseumTime loads the state not shown after it)
		if (Target.Platform.ToString() == "Wasm")
		{
			PrivateDependencyModuleNames.Add("WasmPage");
		}
	}
}
