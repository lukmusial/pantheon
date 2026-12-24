// The sound, in the world: sources placed where they would be, heard from the camera by the engine's own
// attenuation (1/r), air absorption (a low-pass with distance), occlusion (traces through the building), stereo
// panning by the listener's heading, and reverb by where the listener stands. The design: reference/sound.md.
//
// In the past:
//   the crowd, 24 emitters over the cavea (12 wedges, a lower and an upper tier), each a murmur and a cheer loop
//     crossfaded by the arena's excitement and raised where the wave of cheering is; roars from the emitters
//     nearest the fight on a landed blow; single shouts from seats on the fight's side;
//   the herald (praeco) on a speaker's platform against the podium wall under the emperor's box;
//   the gladiators' salute from the four pairs on the line before the box;
//   clashes at each bout's fight, on that bout's own blows (AColosseumArena::GetBoutClashes, GetBoutHits);
//   the city round the building, from the piazza and the streets.
// In the ruin: wind (not placed), a few birds on ledges and in trees, each only now and then, the modern city
// from the edges of the map.
// At a switch to the ruin the people stop under a gust of wind; the ruin's sounds come in behind it. With the
// ghosts off (G) the people are silent too.
//
// The film (AColosseumGameMode, -ColosseumFilm) is rendered with -DeterministicAudio: the audio device renders
// offline, one frame of audio per engine tick, so the recording (StartRecording / StopRecording, the main submix
// to <film folder>/mix_ue.wav) is in step with the saved frames. Options:
//   -ColosseumSoundStems         also record the four submixes (crowd, voices, arena, ambience) as stem_*.wav
//   -ColosseumSoundOcclusion=0   no occlusion (for comparing)
//   -ColosseumSoundGain=<x>      everything louder or quieter
//   -ColosseumSoundLog           a line per sound event in the log

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "ColosseumSound.generated.h"

class AColosseumArena;
class AColosseumTime;
class UAudioComponent;
class UReverbEffect;
class USoundAttenuation;
class USoundSubmix;
class USoundWave;

UCLASS()
class COLOSSEUM_API AColosseumSound : public AActor
{
	GENERATED_BODY()

public:
	AColosseumSound();

	virtual void Tick(float DeltaSeconds) override;

	void SetTime(AColosseumTime* InTime);
	/** The film: the herald and the salute go by the film's clock (seconds), not by the games' programme. */
	void SetFilmClock(float Seconds);
	/** Record the main mix (and with -ColosseumSoundStems the four submixes) from this tick on. */
	bool StartRecording();
	/** Stop and write <Folder>/mix_ue.wav (32-bit float, 48 kHz stereo); true if written. */
	bool StopRecording(const FString& Folder);

	/** The film's moments, seconds (as tools/film_mix.py: ANNOUNCER_AT, SALUTE_AT). */
	static constexpr float FilmAnnouncerAt = 20.0f;
	static constexpr float FilmSaluteAt = 37.65f;   // (the film's raise is at 37.5 s: "Ave!" as the weapons reach the top)

	/** The walk-through's arrival (AColosseumArrival) gives these cues itself while the games are held: the herald
	 * (true if he speaks), the eight's salute, and a roar from the wedges of seats nearest Towards (world cm). */
	bool Announce();
	void Salute();
	float SaluteLength() const;   // seconds: the gladiators' shout
	TArray<float> SaluteWords() const;   // where its words fall, per pair (AColosseumArena::SaluteVoices)
	void Roar(const FVector& Towards);
	void SaluteRoar();   // the crowd's answer as the gladiators' salute ends
	float GetHeraldSeconds() const;
	bool IsHeraldSpeaking() const;
	/** The crowd bed as last set: its level (0-1, before the gain) and the share of cheering in it (0 murmur, 1 cheer). */
	float GetCrowdLevel() const { return LastBed; }
	float GetCheerShare() const { return LastMix; }

protected:
	virtual void BeginPlay() override;

private:
	enum class EGroup : uint8 { People, City, Ruin };
	enum class ERoom : uint8 { None, Outside, Open, Passage };

	struct FPending
	{
		double At = 0.0;
		USoundWave* Sound = nullptr;                 // held by the members below
		FVector Pos = FVector::ZeroVector;
		float Volume = 1.0f;
		USoundAttenuation* Attenuation = nullptr;    // none: not placed
		EGroup Group = EGroup::People;
		float StartTime = 0.0f;
	};
	struct FBird
	{
		double Next = 0.0;    // when it next sings (or stops)
		bool bSinging = false;
	};

	USoundWave* Load(const TCHAR* Name) const;
	USoundAttenuation* MakeAttenuation(float RefMetres, float FalloffMetres, float LpfNearMetres, float LpfFarMetres, float LpfFarHz,
		float OcclusionHz, float OcclusionGain, float SpreadMetres, float ReverbNear, float ReverbFar) const;
	UReverbEffect* MakeReverb(float Decay, float Gain, float ReflectionsGain, float ReflectionsDelay, float LateGain, float LateDelay,
		float Density, float Diffusion, float GainHF, float DecayHFRatio) const;
	UAudioComponent* MakeLoop(USoundWave* Sound, const FVector& Pos, USoundAttenuation* Att, float StartTime);
	UAudioComponent* PlayAt(USoundWave* Sound, const FVector& Pos, float Volume, USoundAttenuation* Att, EGroup Group, float StartTime = 0.0f);
	void Schedule(float Delay, USoundWave* Sound, const FVector& Pos, float Volume, USoundAttenuation* Att, EGroup Group, float StartTime = 0.0f);
	bool Heard(EGroup Group) const;
	void Cut(EGroup Group, float FadeSeconds);
	void Clash(int32 Bout, bool bHit);
	/** The salute's voices, From seconds into their shout. */
	void Shout(float From);
	/** The arena's clock, which stands still while the arena is not shown: the herald and the salute go by it. */
	double GamesTime() const;
	/** The people are heard again: the herald and the shout go on from where the arena is. */
	void ResumeVoices();
	/** A group's loops: stopped once it has faded out (silent, they would still take a voice each), and started again
	 * where they would be. Not in the film. */
	void RunLoops(EGroup Group, bool bOn);
	FVector SeatToward(const FVector& Where, float Jitter);
	void UpdateRoom();
	void Log(const FString& What) const;

	UPROPERTY()
	TObjectPtr<AColosseumTime> Time;
	UPROPERTY()
	TObjectPtr<AColosseumArena> Arena;

	// the recordings (/Game/Runtime/Sound, ue/scripts/sound.py)
	UPROPERTY()
	TObjectPtr<USoundWave> Murmur;
	UPROPERTY()
	TObjectPtr<USoundWave> Cheer;
	UPROPERTY()
	TObjectPtr<USoundWave> CityAncient;
	UPROPERTY()
	TObjectPtr<USoundWave> CityModern;
	UPROPERTY()
	TObjectPtr<USoundWave> Wind;
	UPROPERTY()
	TObjectPtr<USoundWave> Birds;
	UPROPERTY()
	TObjectPtr<USoundWave> Gust;
	UPROPERTY()
	TObjectPtr<USoundWave> Announcer;
	UPROPERTY()
	TObjectPtr<USoundWave> SaluteVoices;
	/** One voice each (salute_1..4): what the four pairs call with, so that no two sources play the same wave. */
	UPROPERTY()
	TArray<TObjectPtr<USoundWave>> SaluteSolo;
	UPROPERTY()
	TArray<TObjectPtr<USoundWave>> Clashes;
	UPROPERTY()
	TArray<TObjectPtr<USoundWave>> Roars;
	UPROPERTY()
	TArray<TObjectPtr<USoundWave>> Calls;   // habet first
	UPROPERTY()
	TArray<TObjectPtr<USoundSubmix>> Stems;

	UPROPERTY()
	TObjectPtr<USoundAttenuation> CrowdAtt;
	UPROPERTY()
	TObjectPtr<USoundAttenuation> VoiceAtt;
	UPROPERTY()
	TObjectPtr<USoundAttenuation> ShoutAtt;
	UPROPERTY()
	TObjectPtr<USoundAttenuation> ClashAtt;
	UPROPERTY()
	TObjectPtr<USoundAttenuation> CityAtt;
	UPROPERTY()
	TObjectPtr<USoundAttenuation> ModernAtt;
	UPROPERTY()
	TObjectPtr<USoundAttenuation> BirdAtt;
	UPROPERTY()
	TObjectPtr<USoundAttenuation> FountainAtt;
	UPROPERTY()
	TArray<TObjectPtr<UReverbEffect>> Rooms;   // by ERoom - 1

	// the loops
	UPROPERTY()
	TArray<TObjectPtr<UAudioComponent>> CrowdMurmur;
	UPROPERTY()
	TArray<TObjectPtr<UAudioComponent>> CrowdCheer;
	TArray<FVector> CrowdPos;
	TArray<float> CrowdAzimuth;     // Unreal atan2(y, x), as the arena's wave
	UPROPERTY()
	TArray<TObjectPtr<UAudioComponent>> CityLoops;
	UPROPERTY()
	TArray<TObjectPtr<UAudioComponent>> ModernLoops;
	UPROPERTY()
	TArray<TObjectPtr<UAudioComponent>> BirdLoops;
	TArray<FBird> BirdState;
	UPROPERTY()
	TObjectPtr<UAudioComponent> RuinWind;
	UPROPERTY()
	TObjectPtr<UAudioComponent> HighWind;
	UPROPERTY()
	TObjectPtr<UAudioComponent> Fountain;    // the Meta Sudans's water (the past)
	UPROPERTY()
	TObjectPtr<UAudioComponent> Herald;
	TArray<TWeakObjectPtr<UAudioComponent>> Shots[3];  // one-shots playing, by group, for a cut
	TArray<FPending> Pending;

	float Level[3] = {0.0f, 0.0f, 0.0f};   // eased loudness of each group
	float Excite = 0.1f;
	float Hush = 0.0f;               // the crowd hushed, from the herald's call to the end of the salute (0 to 1)
	int32 SaluteRoarsHeard = -1;
	float LastBed = 0.0f;
	float LastMix = 0.0f;
	TArray<int32> LastClashes, LastHits;
	bool bWasSwitching = false;
	bool bCutPeople = false;     // a switch to the ruin is under way: the people are gone
	bool bCutRuin = false;
	bool bWasSaluting = false;
	bool bWasRaised = false;
	bool bFirstTick = true;
	float FilmClock = -1.0f;     // < 0: not the film
	bool bAnnounced = false;
	bool bSaluted = false;
	double HeraldAt = -1.0;          // GamesTime when he began (< 0: he does not speak)
	double HeraldEnds = -1.0;        // GamesTime
	double SaluteDue = -1.0;         // GamesTime: the programme's salute to come
	double ShoutAt = -1.0;           // GamesTime when the shout began
	bool bWasHeard[3] = {false, false, false};
	bool bLoopsOn[3] = {true, true, true};
	TMap<const UAudioComponent*, float> LoopStart;   // where in its recording each loop began
	ERoom Room = ERoom::None;
	float Gain = 1.0f;
	bool bOcclusion = true;
	bool bLog = false;
	bool bRecording = false;
	bool bStems = false;
	bool bFilm = false;
	int32 ClashCount = 0;
	int32 RoarCount = 0;
	FRandomStream Rand;
};
