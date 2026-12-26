#include "ColosseumVisitor.h"

#include "ColosseumArrival.h"
#include "ColosseumCrowd.h"
#include "ColosseumTime.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "Camera/CameraComponent.h"
#include "Components/CapsuleComponent.h"
#include "Monuments.h"

const FName AColosseumVisitor::Past(TEXT("past"));
const FName AColosseumVisitor::Ruin(TEXT("ruin"));

namespace
{
	// Eye positions and what they look at, Blender metres (z: arena floor 0). Every name exists in both states; the
	// visitor stands on the nearest floor (AMonumentsVisitor::GoTo), so the eye heights need not be exact.
	TArray<FMonumentsViewpoint> MakeViewpoints()
	{
		const FName P = AColosseumVisitor::Past, R = AColosseumVisitor::Ruin;
		return {
			// the start: on the sand at the east end, looking west past the emperor's box; today on the modern deck at the
			// east end. The full view tour (and a player who presses T here) sees today from the first one: at its old
			// place (-20, -4) the switch dropped the visitor into a closed cell of the cellars facing a brick wall; from
			// (20, -4) it lands on the deck's west edge with the arena and the cellars in front
			{TEXT("Arena"), FVector(20.0, -4.0, 1.7), FVector(-30.0, -16.0, 10.0), P},
			{TEXT("Arena"), FVector(26.0, 4.0, 1.7), FVector(-30.0, 0.0, 9.0), R},
			{TEXT("Outer corridor"), FVector(10.0, 72.3, 1.7), FVector(-12.0, 72.0, 3.0), P},
			{TEXT("Outer corridor"), FVector(10.0, 72.3, 1.7), FVector(-12.0, 72.0, 3.0), R},
			{TEXT("Stairs"), FVector(17.5, 64.0, 1.6), FVector(24.0, 50.0, 4.0), P},
			{TEXT("Stairs"), FVector(17.5, 64.0, 1.6), FVector(24.0, 50.0, 4.0), R},
			{TEXT("Seats"), FVector(-14.0, -44.0, 16.0), FVector(6.0, 20.0, 8.0), P},
			{TEXT("Seats"), FVector(-12.0, -47.5, 13.25), FVector(10.0, 20.0, 8.0), R},
			// the wooden gallery at the top; today the top of the standing north wall, flying
			{TEXT("Top"), FVector(8.6, -67.6, 32.6), FVector(-20.0, 40.0, 20.0), P},       // on the gallery's fourth row
			{TEXT("Top"), FVector(14.0, 78.0, 52.0), FVector(0.0, 0.0, 10.0), R, true},
			// over the trapdoors to the cellars; today down in the cellars
			{TEXT("Hypogeum"), FVector(-9.0, -6.5, 1.7), FVector(9.0, -6.5, 0.0), P},
			{TEXT("Hypogeum"), FVector(-20.0, 0.0, -4.5), FVector(20.0, 0.5, -3.0), R},
			{TEXT("North piazza"), FVector(35.0, 104.0, 1.7), FVector(0.0, 60.0, 20.0), P},
			{TEXT("North piazza"), FVector(35.0, 104.0, 1.7), FVector(0.0, 60.0, 20.0), R},
			// the fountain; today its outline and the Arch of Constantine beyond
			{TEXT("Meta Sudans"), FVector(-108.0, -45.0, 1.1), FVector(-125.6, -59.1, 7.0), P},
			{TEXT("Meta Sudans"), FVector(-108.0, -70.0, 1.1), FVector(-115.1, -92.5, 9.0), R},
			{TEXT("From the air"), FVector(130.0, -190.0, 130.0), FVector(0.0, 0.0, 8.0), P, true},
			{TEXT("From the air"), FVector(130.0, -190.0, 130.0), FVector(0.0, 0.0, 8.0), R, true},
		};
	}
}

AColosseumVisitor::AColosseumVisitor()
{
	CommandPrefix = TEXT("Colosseum");
	// 1.64 m tall, the eye at 1.48 m: the doorways from the second floor to the first walkway leave 2.0 m under
	// the seats' slope at the top step, where the Pantheon's 1.76 m visitor stuck by 3 cm (the reach test)
	GetCapsuleComponent()->InitCapsuleSize(30.0f, HalfHeight);
	EyeAboveCapsuleCentre = Eye;
	Camera->SetRelativeLocation(FVector(0.0, 0.0, Eye));
	BaseEyeHeight = Eye;
	// the passages under the past's seats get no daylight at all (pure black, renders/walk/lantern_0); with the
	// histogram exposure adapting, 0.3 cd lights them as a dim stucco passage and is lost in daylight (lantern_sheet2)
	LanternCandela = 0.3f;
	bQualityKeys = false;     // 1 2 3 are the crowd's share here (AColosseumGameMode)
	Viewpoints = MakeViewpoints();
	TourStates = {Past, Ruin};
	WorldState = Past;
	FallLimit = -3000.0f;     // the cellars are 6 m down; the ground ends 2.6 km out
	HelpLines = {
		TEXT("THE COLOSSEUM, c. 130 AD AND TODAY"),
		TEXT(""),
		TEXT("W A S D / arrows     walk"),
		TEXT("Mouse                look"),
		TEXT("Shift                faster"),
		TEXT("F                    fly / walk"),
		TEXT("E / Space, Q / C     up, down (flying); Space jumps when walking"),
		TEXT("Mouse wheel, + -     zoom (up to 15x)"),
		TEXT("Right mouse / Z      hold to look closer"),
		TEXT("Tab                  next viewpoint"),
		TEXT("T                    c. 130 AD / today"),
		TEXT("G                    crowd and games on / off"),
		TEXT("1 2 3                crowd: half, three quarters, all"),
		TEXT("[ ]                  darker, brighter"),
		TEXT("R                    reset zoom and brightness"),
		TEXT("H                    show / hide this help"),
		TEXT("Esc                  quit"),
		TEXT(""),
		TEXT("Twenty little tile invaders hide in and around the building,"),
		TEXT("some only in 130 AD, some only today."),
	};
}

FTransform AColosseumVisitor::StartTransform()
{
	const FMonumentsViewpoint V = MakeViewpoints()[0];
	const FVector At = Monuments::FromBlender(V.Position);
	const FRotator Rot = (Monuments::FromBlender(V.LookAt) - At).Rotation();
	return FTransform(FRotator(0.0, Rot.Yaw, 0.0), At - FVector(0.0, 0.0, Eye));
}

FRotator AColosseumVisitor::StartRotation() const
{
	// the walk starts in the west gate's passage, not at the first viewpoint (the east end, looking west): held at that
	// one's direction, the visitor started facing out of the building with the arena behind (seen 2026-12-26)
	return AColosseumArrival::Wanted() ? AColosseumArrival::StartTransform().Rotator() : Super::StartRotation();
}

AColosseumTime* AColosseumVisitor::GetTime() const
{
	TActorIterator<AColosseumTime> It(GetWorld());
	return It ? *It : nullptr;
}

void AColosseumVisitor::RequestWorldState(FName State)
{
	AColosseumTime* Time = GetTime();
	if (Time && !Time->IsSwitching())
	{
		Time->SetPast(State == Past);
		GetWorld()->FlushLevelStreaming(EFlushLevelStreamingType::Visibility);
	}
}

bool AColosseumVisitor::IsWorldReady() const
{
	const AColosseumTime* Time = GetTime();
	return Time && Time->IsReady() && !Time->IsSwitching();
}

bool AColosseumVisitor::IsViewSettled(FString* Why) const
{
	// the near crowd placed for this view (the view tour's still of v_p3 once lacked the front rows)
	const AColosseumTime* Time = GetTime();
	const AColosseumCrowd* Crowd = Time ? Time->GetCrowd() : nullptr;
	return !Crowd || Crowd->IsNearSettled(Why);
}
