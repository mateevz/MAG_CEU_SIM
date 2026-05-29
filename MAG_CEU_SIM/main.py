from system_tank_plus_like_urnik import System
import matplotlib.pyplot as plt # type: ignore
from writer import SystemPlotDataWriter



def main():
    
    t_s = 60.0 #časovni korak
    cp = 4200.0 #specifična toplota vode [J/kgK]

    # PID parameters for tank mixing valve
    tank_pid_params = {
        "dt": t_s,
        "kp": 0.0015,  #    
        "ki": 0.0001,    
        "kd": 0.00000, 
        "u_min": 0.1, #minimalna odprtost ventila
        "u_max": 0.9, #maksimalna odprtost ventila
        "dy_max": 0.05,  #omejitev spremembe odprtosti ventila na 5% na časovni korak
    }

    # PID parameters for gas cascade
    cascade_pid_params = {
        "kp": 0.4,     
        "ki": 0.00003,    
        "kd": 0.0,
        "d_u": 0.05 ,     
                      
    }
    #PID parametri za regulacijo setpointa na zalogovniku
    tank_pid_params_1 = {
        "dt": t_s,
        "kp": 0.0015,     
        "ki": 0.0001,    
        "kd": 0.00000,
        "u_min": 0.1,
        "u_max": 0.6, #bolj ga omejimo navzgor, čeprav nebi smel nikoli iti tako visoko
        "dy_max": 0.05,  
             
    }
    # Parametri zalogovnika
    tank_params = {
        "N": 100,
        "r": 1.6,
        "H": 5.5,
        "T_init": 35.0,
        "T_amb": 16.0,
        "rho": 1000.0,
        "cp": cp,
        "k_cond": 0.7,
        "U_loss": 0.0001,
        "T_max": 95.0,
        "dt": t_s,
    }
    # Parametri kotla
    boiler_params = {
        "P_bm": 87.81,
        "tau_bm": 10 * 60.0,
        "cp": cp,
        "T_out": 80.0,
        "t_s": t_s,
    }
    # Parametri kogeneracije
    cogen_params = {
        "P_bm": 87.62,
        "tau_bm": 20 * 60.0,
        "cp": cp,
        "T_out": 77.0,
        "t_s": t_s,
    }

    # Parametri usklajeni z razredom GasCascade
    kaskade_params = {
        "dt": t_s,
        "tau": 20*60.0,
        "T_max": 65.0,
        "T_out_init": 30.0,
        "P_max_kW": 420.0,
        "cp": cp,
        **cascade_pid_params,  # Include PID params here
    }
    # Parametri odjema
    load_params_copy = {
        "cp": cp,
        "T_return_min": 20.0,
        "T_break": 10.0,
        "T_supply_min": 25.0,
        "T_supply_max": 90.0,
        "dT_min": 3.0,
        "dT_max": 25.0,
        "mode_podatki_on": True,  # Set to False to use file input instead of step input
    }
    #inicializacija sistema
    sim = System(
        t_s=t_s,
        tank_params=tank_params,
        boiler_params=boiler_params,
        cogen_params=cogen_params,
        load_params=load_params_copy,
        kaskade_params=kaskade_params,
        tank_pid_params=tank_pid_params,
        tank_pid_params_1=tank_pid_params_1,  
        cp=cp,
        sim_hours=24.0,
        y1_max_active=0.9,
        #kateri file je vhodni, lahko se sreminja z step inputom--("input_step_test_2026_01_01_5d_1min.txt"), pri tem je treba dati mode_podatki_on na False
        file_name="input_zalogovnik_2026_01_04_06_to_2026_01_17_2359_s_predtokom.csv",
    )

    #poženemo simulacijo
    df_sim = sim.run()

    #zagon writerja za izvoz podatkov
    #writer = SystemPlotDataWriter(df_sim) 

    #izpis energijskih bilanc in porabe energije
    #print(writer.available_columns()) 

    #izvoz podatkov za graf razdelilnika
    """writer.export_preset(
        preset_name="razdelilnik",
        out_path="sim_razdelilnik.txt",
    )
"""
    #glavni plot sistema
    sim.plot()
    
    #izpis energijskih bilanc in porabe energije za obdobje od 2026-01-05 08:00:00 dalje
    energy_df = sim.print_energy_simple(
    accounting_start="2026-01-05 08:00:00"
        )
    sim.plot_heatmap()
    sim.plot_powers()
    sim.plot_controllers()

    #posebej izpis za ventile in režim regulacije skozi celotno obdobje
    """ fig, axes = sim.plot_valves_and_control_mode(
    save_path="slika_ventili_rezim_regulacije_celo_obdobje.png",
    )"""

    plt.show()


if __name__ == "__main__":
    main()
    