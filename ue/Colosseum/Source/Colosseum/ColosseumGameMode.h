// Spawns the time switch. Keys: T past / ruin, G ghosts, 1 2 3 crowd of 50, 75 or 100 %.
// -ColosseumBench=<folder>: measures fixed viewpoints with and without ghosts, films two switches, quits.

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/GameModeBase.h"
#include "ColosseumGameMode.generated.h"

class AColosseumTime;

UCLASS()
class COLOSSEUM_API AColosseumGameMode : public AGameModeBase
{
	GENERATED_BODY()

public:
	AColosseumGameMode();

	virtual void Tick(float DeltaSeconds) override;
	virtual void RestartPlayer(AController* NewPlayer) override;

protected:
	virtual void BeginPlay() override;

private:
	struct FStep
	{
		FString Name;
		FVector Eye;      // Blender metres
		FVector LookAt;
		bool bPast = true;
		bool bGhosts = false;
		bool bSwitch = false;
		float Fov = 90.0f;
		int32 Quality = 3;
	};

	void Place(const FStep& Step) const;
	void SetQuality(int32 Quality) const;
	void QualityLow() { SetQuality(1); }
	void QualityMid() { SetQuality(2); }
	void QualityHigh() { SetQuality(3); }
	void Shoot(const FString& Name) const;
	void TickBench(float DeltaSeconds);

	UPROPERTY()
	TObjectPtr<AColosseumTime> Time;

	FString BenchDir;
	TArray<FStep> Steps;
	int32 StepIndex = -1;
	float StepTime = 0.0f;
	int32 Frames = 0;
	double FrameSum = 0.0;
	double GpuSum = 0.0;
	bool bShot = false;
	int32 SwitchShot = 0;
	bool bSaveSwitch = false;   // saving every frame slows the switch, so timing runs leave it off
	FString Report;
};
